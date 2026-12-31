package main

import (
	"strings"
	"testing"
	"testing/fstest"
)

func TestLinks(t *testing.T) {
	root := fstest.MapFS{"README.md": {}, "docs/a file.png": {}}
	input := "[home](../README.md#top) ![image](a%20file.png) [web](https://example.org) [here](#here)\n~~~\n[skip](ignore)\n~~~\n[lost](missing.md) [escape](../../outside)"
	n, issues := check(root, "docs/start.md", input)
	if n != 4 || len(issues) != 2 || !strings.Contains(issues[0], "start.md:5: missing.md") || !strings.Contains(issues[1], "outside") {
		t.Fatalf("%d links, %v", n, issues)
	}
}

func TestRootAndMalformed(t *testing.T) {
	n, issues := check(fstest.MapFS{"README.md": {}}, "docs/start.md", "[home](/README.md) [bad](%xx)")
	if n != 2 || len(issues) != 1 || !strings.Contains(issues[0], "%xx") {
		t.Fatalf("%d links, %v", n, issues)
	}
}
