package ops

import (
	"encoding/csv"
	"encoding/hex"
	"errors"
	"flag"
	"fmt"
	"io"
	"math"
	"os"
	"slices"
	"strconv"
	"strings"
)

type Totals struct {
	Entries, Lines, Audit  int
	EachSideETB, AuditHead string
}

func inspect(input io.Reader, pin string) (Totals, error) {
	var t Totals
	r := csv.NewReader(input)
	header, e := r.Read()
	if e != nil || !slices.Equal(header, []string{"kind", "ref", "num", "debit", "credit"}) {
		return t, errors.New("unexpected snapshot header")
	}
	var ref string
	var debit, credit, total int64
	var line int
	prev := strings.Repeat("0", 64)
	closeEntry := func() error {
		if ref != "" && (line < 2 || debit != credit) {
			return fmt.Errorf("entry %d out of balance", t.Entries)
		}
		return nil
	}
	for {
		x, err := r.Read()
		if err == io.EOF {
			break
		}
		if err != nil {
			return t, err
		}
		switch x[0] {
		case "line":
			if x[1] == "" || t.Audit > 0 {
				return t, errors.New("invalid journal reference or order")
			}
			if ref != x[1] {
				if err := closeEntry(); err != nil {
					return t, err
				}
				if ref > x[1] {
					return t, errors.New("journal order or duplicate")
				}
				ref = x[1]
				line = 0
				debit = 0
				credit = 0
				t.Entries++
			}
			line++
			t.Lines++
			d, a := cents(x[3])
			c, b := cents(x[4])
			if a != nil || b != nil || (d == 0) == (c == 0) || x[2] != strconv.Itoa(line) || d > math.MaxInt64-total || c > math.MaxInt64-credit {
				return t, fmt.Errorf("invalid journal line %d", t.Lines)
			}
			debit += d
			credit += c
			total += d
		case "audit":
			t.Audit++
			digest, err := hex.DecodeString(x[3])
			if x[1] != strconv.Itoa(t.Audit) || x[2] != prev || err != nil || len(digest) != 32 || x[3] == prev || x[4] != "" {
				return t, fmt.Errorf("audit link failure at %d", t.Audit)
			}
			prev = x[3]
		default:
			return t, errors.New("unexpected record type")
		}
	}
	if err := closeEntry(); err != nil {
		return t, err
	}
	if t.Entries == 0 || t.Audit == 0 {
		return t, errors.New("missing journals or audit trail")
	}
	if pin != "" && pin != prev {
		return t, errors.New("audit head does not match checkpoint")
	}
	t.AuditHead = prev
	t.EachSideETB = etb(total)
	return t, nil
}
func Inspector(args []string, w io.Writer) error {
	f := flag.NewFlagSet("inspector", flag.ContinueOnError)
	p := f.String("file", "-", "snapshot CSV or - for stdin")
	pin := f.String("head", "", "independently recorded final audit hash")
	if err := parse(f, args); err != nil {
		return err
	}
	input := os.Stdin
	if *p != "-" {
		a, err := os.Open(*p)
		if err != nil {
			return err
		}
		defer a.Close()
		input = a
	}
	t, err := inspect(input, *pin)
	if err != nil {
		return err
	}
	return emit(w, t)
}
