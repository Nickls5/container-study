#!/bin/sh

id

cat /input/read.txt
echo "read=$?"

printf 'changed\n' >> /input/edit.txt
echo "write=$?"

rm /input/delete.txt
echo "delete=$?"

cat /input/read.txt > /output/result.txt
echo "output=$?"
