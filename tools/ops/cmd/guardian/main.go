package main

import (
	"github.com/Micah-SW/cooperative-financial-erp/tools/ops"
	"os"
)

func main() { os.Exit(ops.Execute(ops.Guardian, os.Args[1:])) }
