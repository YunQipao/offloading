旧版仅保留模拟研究和算法源码。执行实验数据已撤出，旧版完整验证与论文构建依赖已撤出的文件。请使用 v14 的统计和稿件。

# Building the anonymous TMC manuscript

The source uses the IEEEtran Computer Society journal layout in two columns. The manuscript is an anonymous research draft. The running header deliberately contains no volume, issue, publication date, article identifier, or institutional affiliation.

## Build

From this directory, run the following commands with Tectonic 0.17 or a compatible release. The first build may download the TeX bundle, including IEEEtran.cls, IEEEtran.bst, the PostScript fonts, and math packages. Keep that cache outside the paper tree. No third-party class or font files need to be committed.

```sh
mkdir -p ../bin/paper
tectonic -X compile --keep-logs --keep-intermediates --outdir ../bin/paper main.tex
python3 -B audit.py --build ../bin/paper
```

The PDF is written to ../bin/paper/main.pdf. Tectonic runs BibTeX automatically. Once the local bundle cache is populated, add --only-cached to the compile command to build offline. Set TECTONIC_CACHE_DIR to a writable absolute directory if the system cache is unavailable. Standard TeX Live installations with the IEEEtran class and bibliography style can also run latexmk -pdf -outdir=../bin/paper main.tex.

## Source map

| File | Contents |
|---|---|
| [main.tex](main.tex) | Class options, title, index terms, notation packages and section order |
| [abstract.tex](abstract.tex) | Abstract text, wrapped by main.tex |
| [introduction.tex](introduction.tex) | Motivation, two-block example, research questions, contributions and the primary comparison |
| [related.tex](related.tex) | Reuse, replication, scheduling, admission and timely service |
| [method.tex](method.tex) | Model, algorithm and analysis |
| [evaluation.tex](evaluation.tex) | Experimental design, simulation results and learned placement |
| [runtime.tex](runtime.tex) | Continuous TCP tests, including closing.tex for limitations and conclusions |
| [extensions.tex](extensions.tex) | Service estimates, paper adaptations and SSH relay |
| [findings.tex](findings.tex) | New experiments and tests of transfer |
| [figures.py](figures.py) | Optional figure regeneration from the archive, using ReportLab 4 and its bundled Vera fonts |
| [refs.bib](refs.bib) | BibTeX records in citation order at typesetting time |
| [READINGS.md](READINGS.md) | Reading notes, source links, selection rationale and remaining verification work, in Chinese |

Use ordinary LaTeX cross-references for tables and figures. The first example is Table `tab:example`. The preamble includes algpseudocode for pseudocode inside a figure, booktabs for tables, and AMS theorem environments. The method and evaluation inputs provide their own section headings.

## Verification

Run `python3 -B audit.py` to check keys and duplicate DOI entries. The optional --build flag additionally checks the generated bibliography, unresolved references, missing glyphs and overfull boxes. The score check also compares the original and follow-up empirical tables with the numerical archives. These checks supplement visual review. They do not verify the substance of citations. For source-level checks and limits, see [READINGS.md](READINGS.md).

To recompute the numerical statements in the introduction from the archived primary panel, run `python3 -B audit.py --scores` in the repository. This verifies the file digest, pairs direct and AR by seed and scenario, and recomputes the on-time percentages and the ratio of mean planning times per offered arrival. It uses the archived wall-clock observations. A new timing experiment will generally yield a different ratio.

The numerical example in Table 1 illustrates a scheduling conflict and is independent of the empirical panel. The manuscript identifies secondary analyses as exploratory. The bibliography distinguishes formal issues from preprints and early-access records. Before submission, review the journal's current author instructions and the closest early-access papers in full.

Figures are embedded for standalone builds. Regenerating them or running --scores requires the complete repository, including v9 and v10.
