//go:build linux || darwin

package ops

import "syscall"

func Free(dir string) (uint64, error) {
	var d syscall.Statfs_t
	err := syscall.Statfs(dir, &d)
	return uint64(d.Bavail) * uint64(d.Bsize), err
}
