import json,csv
from pathlib import Path
rows=list(csv.DictReader(open('results/statistics.csv')))
html="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>计算卸载 · v14 配对统计</title>
<style>body{font:15px/1.65 system-ui;color:#173348;margin:3% 4%;background:#f5f8fa}h1{line-height:1.25}b{color:#067a68}section{background:white;padding:16px;border-radius:12px;overflow:auto;max-height:63vh}select{padding:8px;margin:5px;border:1px solid #c3d0d2;background:white;border-radius:6px;font-size:15px;color:inherit}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;white-space:nowrap}td,th{padding:6px 10px;text-align:right;border-bottom:1px solid #e0e7eb}th{position:sticky;top:-16px;background:#16374b;color:white}td:first-child,th:first-child{text-align:left}tr:hover,.base{background:#e7f4f1}small{color:#4d6573}p{max-width:1050px}</style>
<b>TOP2　/　V14　·　仿真研究</b><h1>按时交付与资源开销</h1>
<p>同一随机种子内先将各场景等权平均。表中为种子均值和样本标准差。差值为当前行减参照，区间为未调整的双侧 95% 配对区间。绿色仅代表 Holm 校正后显著，方向需结合指标判断。</p>
<label>实验<select id="g"></select></label><label>场景<select id="c"></select></label><label>指标<select id="m"></select></label>
<p id="info"></p><section><table><thead><tr><th>方法</th><th>均值 ± SD</th><th>参照</th><th>差值</th><th>95% 区间</th><th>原始 p</th><th>Holm p</th></tr></thead><tbody id="body"></tbody></table></section>
<p>native 保留适配决策，eft 只允许超时改道。adm、reuse、dup、fallback 分别累计加入准入、在途复用、补算、改道。all 使用旧公共框架，aligned 为查询估价对齐的 He＋。共享查询 Direct 对应 shared。</p>
<small>bw 表示带宽 Mb/s，rate 表示每批到达模式，0 为混合，−4 为突发。mc 表示查询百万周期，share 为共享概率百分数。CPU 核时由模拟日历累计，控制器计时单列。每一实验场景内的全部方法和八项指标共同校正。</small>
<script>const data=DATA;
const $=id=>document.getElementById(id);
function menu(id,d){$(id).replaceChildren(...Object.entries(d).map(([k,v])=>new Option(v,k)))}
menu('g',{main:'主对比',enhancement:'增强阶梯',ablation:'消融',sensitivity:'敏感性 · 同条件比方法',change:'敏感性 · 同方法比条件'});
menu('m',{on:'按时率 %',reject:'拒绝率 %',work:'计算量 MC/应用',traffic:'通信量 kB/应用',p99:'调度 P99 μs/批',plan:'规划 μs/批',cpu:'服务 CPU 核毫秒/应用',controller:'控制器 CPU μs/应用'});
function cells(){let a=data.filter(r=>r.group===$('g').value);menu('c',Object.fromEntries(a.map(x=>[x.cell,x.cell==='all'?'全部':x.cell])));show()}
const n=x=>(+x).toFixed(3), p=x=>x===''?'—':(+x).toPrecision(3);
function show(){const a=data.filter(x=>x.group===$('g').value&&x.cell===$('c').value&&x.metric===$('m').value);
$('info').textContent=a[0].seeds+' 个配对种子　·　'+a.length+' 种方法';
$('body').innerHTML=a.map(x=>{let ref=x.arm===x.reference;return '<tr class="'+(ref?'base':'')+'"><td>'+x.arm+'</td><td>'+n(x.mean)+' ± '+n(x.sd)+'</td><td>'+x.reference+'</td><td>'+(ref?'—':n(x.delta))+'</td><td>'+(ref?'—':'['+n(x.ci_low)+', '+n(x.ci_high)+']')+'</td><td>'+p(x.p)+'</td><td>'+(x.p_holm&&+x.p_holm<.05?'<b>'+p(x.p_holm)+'</b>':p(x.p_holm))+'</td></tr>'}).join('')}
$('g').onchange=cells;$('c').onchange=$('m').onchange=show;cells()</script></html>"""
Path('statistics.html').write_text(html.replace('DATA',json.dumps(rows)))
