package ops

import (
	"crypto/sha256"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestArchive(t *testing.T) {
	p := filepath.Join(t.TempDir(), "bank.sql.gz.enc")
	data := []byte("Salted__" + strings.Repeat("x", 64))
	sum := fmt.Sprintf("%x", sha256.Sum256(data))
	if err := os.WriteFile(p, data, 0600); err != nil {
		t.Fatal(err)
	}
	if _, e := verifyArchive(p, ""); e == nil {
		t.Fatal("missing checksum")
	}
	if err := os.WriteFile(p+".sha256", []byte(sum+"  bank.sql.gz.enc\r\n"), 0600); err != nil {
		t.Fatal(err)
	}
	if e := Guardian([]string{"-archive", p}, io.Discard); e != nil {
		t.Fatal(e)
	}
	if _, e := verifyArchive(p, "bad"); e == nil {
		t.Fatal("malformed")
	}
	data[12]++
	if err := os.WriteFile(p, data, 0600); err != nil {
		t.Fatal(err)
	}
	if _, e := verifyArchive(p, sum); e == nil {
		t.Fatal("changed data")
	}
}
