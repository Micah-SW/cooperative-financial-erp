package ops

import (
	"strings"
	"testing"
)

func TestInspect(t *testing.T) {
	head := strings.Repeat("a", 64)
	data := "kind,ref,num,debit,credit\nline,A,1,1.01,0\nline,A,2,0,1.01\naudit,1," + strings.Repeat("0", 64) + "," + head + ",\n"
	result, e := inspect(strings.NewReader(data), head)
	if e != nil || result.EachSideETB != "1.01" {
		t.Fatal(result, e)
	}
	for _, pair := range [][2]string{{"1.01", "1.00"}, {"1.01", "1.001"}, {"A,2", "A,1"}, {"audit,1", "audit,2"}, {"000", "001"}, {"0,1.01", "1,1.01"}} {
		if _, e := inspect(strings.NewReader(strings.Replace(data, pair[0], pair[1], 1)), head); e == nil {
			t.Fatal(pair)
		}
	}
	if _, e := inspect(strings.NewReader(data), "wrong"); e == nil {
		t.Fatal("checkpoint")
	}
}
