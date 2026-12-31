// Command doccheck checks inline Markdown links without contacting external sites.
package main

import (
	"fmt"
	"io/fs"
	"net/url"
	"os"
	"path"
	"regexp"
	"strings"
)

var inline = regexp.MustCompile("\\]\\(([^\\s)]+)\\)")

func check(root fs.FS, file string, data string) (int, []string) {
	var problems []string
	count := 0
	fence := ""
	for i, line := range strings.Split(data, "\n") {
		trimmed := strings.TrimSpace(line)
		if fence != "" {
			if strings.HasPrefix(trimmed, fence) {
				fence = ""
			}
			continue
		}
		if strings.HasPrefix(trimmed, "~~~") || strings.HasPrefix(trimmed, "```") {
			fence = trimmed[:3]
			continue
		}
		for _, match := range inline.FindAllStringSubmatch(line, -1) {
			u, err := url.Parse(match[1])
			if err == nil {
				if u.IsAbs() || u.Host != "" || u.Path == "" {
					continue
				}
				target := path.Join(path.Dir(file), u.Path)
				if path.IsAbs(u.Path) {
					target = path.Clean(u.Path)[1:]
				}
				_, err = fs.Stat(root, target)
			}
			count++
			if err != nil {
				problems = append(problems, fmt.Sprintf("%s:%d: %s (%v)", file, i+1, match[1], err))
			}
		}
	}
	return count, problems
}

func run(dir string) error {
	root, err := os.OpenRoot(dir)
	if err != nil {
		return err
	}
	defer root.Close()
	files, links, broken := 0, 0, 0
	for _, folder := range []string{".", "docs", ".github"} {
		err = fs.WalkDir(root.FS(), folder, func(file string, d fs.DirEntry, err error) error {
			if err != nil {
				return err
			}
			if d.IsDir() {
				if file == "docs/archive" || (folder == "." && file != ".") {
					return fs.SkipDir
				}
				return nil
			}
			if path.Ext(file) != ".md" {
				return nil
			}
			data, err := root.ReadFile(file)
			if err != nil {
				return err
			}
			n, issues := check(root.FS(), file, string(data))
			files++
			links += n
			broken += len(issues)
			for _, issue := range issues {
				fmt.Fprintln(os.Stderr, issue)
			}
			return nil
		})
		if err != nil {
			return err
		}
	}
	fmt.Printf("%d documents, %d local links, %d broken\n", files, links, broken)
	if broken != 0 || links == 0 {
		return fmt.Errorf("documentation check failed")
	}
	return nil
}

func main() {
	if len(os.Args) != 2 {
		fmt.Fprintln(os.Stderr, "usage: doccheck REPOSITORY")
		os.Exit(2)
	}
	if err := run(os.Args[1]); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
