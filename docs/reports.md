# Reports

[Back to the README](../README.md)

Each part of the project has a LaTeX report in `reports/part-N/`, with the
delivered version kept next to its source as `part-N.pdf`. They are built with
[Tectonic](https://tectonic-typesetting.github.io/en-US/install.html), one
binary that downloads the LaTeX packages it needs on the first build:

```bash
brew install tectonic                  # macOS (see the link above for Windows and Linux)
tectonic reports/part-1/main.tex       # writes reports/part-1/main.pdf
```

The notebooks save their figures into `reports/part-N/figures/`, so each
report always shows what the code produced. Built PDFs (`main.pdf`) are
git-ignored.
