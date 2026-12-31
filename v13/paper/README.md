旧版仅保留模拟研究和算法源码。执行实验数据已撤出，旧版完整验证与论文构建依赖已撤出的文件。请使用 v14 的统计和稿件。

# Manuscript build

This anonymous draft uses IEEEtran, BibTeX and algpseudocode. Build in this directory with Tectonic. The first build may need a TeX bundle. Existing vector graphics are included. Rebuilding them also requires the archived v13/results including tables directory and ReportLab.

~~~sh
python3 -B figures.py
mkdir -p ../bin/paper
tectonic -X compile --keep-logs --keep-intermediates --outdir ../bin/paper main.tex
python3 -B audit.py --build ../bin/paper
~~~

The audit checks distinct bibliography entries, resolved citations, overfull boxes and missing characters. Check the actual numerical summaries with ../verify.sh in the full repository. The manuscript uses adapted implementations and a relayed hybrid experiment. It is a research draft. Confirm current journal instructions, author details and rights before submission.
