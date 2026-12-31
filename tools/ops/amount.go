package ops

import (
	"errors"
	"fmt"
	"strconv"
	"strings"
)

func cents(raw string) (int64, error) {
	a, b, dot := strings.Cut(raw, ".")
	if a == "" || len(a) > 13 || (dot && (len(b) == 0 || len(b) > 2)) {
		return 0, errors.New("invalid amount")
	}
	for _, r := range a + b {
		if r < '0' || r > '9' {
			return 0, errors.New("expected unsigned decimal")
		}
	}
	return strconv.ParseInt(a+(b + "00")[:2], 10, 64)
}
func etb(n int64) string {
	if n < 0 {
		return "-" + etb(-n)
	}
	return fmt.Sprintf("%d.%02d", n/100, n%100)
}
