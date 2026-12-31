package ops

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
)

func verifyArchive(p, expected string) (int64, error) {
	if !strings.HasSuffix(p, ".sql.gz.enc") {
		return 0, errors.New("expected encrypted .sql.gz.enc archive")
	}
	if expected == "" {
		file, e := os.Open(p + ".sha256")
		if e != nil {
			return 0, e
		}
		defer file.Close()
		data, e := io.ReadAll(io.LimitReader(file, 4097))
		parts := strings.Fields(string(data))
		if e != nil || len(data) > 4096 || len(parts) == 0 {
			return 0, errors.New("invalid checksum file")
		}
		expected = parts[0]
	}
	digest, e := hex.DecodeString(expected)
	if e != nil || len(digest) != 32 {
		return 0, errors.New("invalid SHA-256")
	}
	a, e := os.Open(p)
	if e != nil {
		return 0, e
	}
	defer a.Close()
	info, e := a.Stat()
	if e != nil || !info.Mode().IsRegular() || info.Size() < 32 {
		return 0, errors.New("empty or incomplete backup")
	}
	header := make([]byte, 8)
	if _, e = io.ReadFull(a, header); e != nil || string(header) != "Salted__" {
		return 0, errors.New("missing ERP archive header")
	}
	h := sha256.New()
	h.Write(header)
	n, e := io.Copy(h, a)
	if e != nil || n+8 != info.Size() || !bytes.Equal(h.Sum(nil), digest) {
		return 0, errors.New("backup checksum mismatch")
	}
	return n + 8, nil
}
func Guardian(args []string, w io.Writer) error {
	f := flag.NewFlagSet("guardian", flag.ContinueOnError)
	file := f.String("archive", "", "encrypted ERP archive")
	pin := f.String("sha256", "", "trusted digest instead of sidecar")
	drill := f.String("rehearse", "", "trusted checkout root for separate disposable Docker rehearsal")
	if err := parse(f, args); err != nil {
		return err
	}
	if *file == "" && (*drill == "" || *pin != "") {
		return errors.New("choose -archive or -rehearse")
	}
	if *file != "" {
		n, e := verifyArchive(*file, *pin)
		if e != nil {
			return e
		}
		fmt.Fprintf(w, "Archive checksum verified (%d bytes). Decryption not tested.\n", n)
	}
	if *drill != "" {
		path, e := filepath.Abs(filepath.Join(*drill, "scripts", "verify_release.ps1"))
		if e != nil {
			return e
		}
		cmd := exec.Command("pwsh", "-NoProfile", "-NonInteractive", "-File", path)
		cmd.Stdout = w
		cmd.Stderr = os.Stderr
		fmt.Fprintln(w, "Running isolated synthetic recovery. No selected archive will be restored.")
		if e := cmd.Run(); e != nil {
			return fmt.Errorf("rehearsal failed: %w", e)
		}
	}
	return nil
}
