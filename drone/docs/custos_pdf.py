"""BOM_TOTAL.md (tabelas de custo) -> CUSTOS.pdf, para abrir no celular ou imprimir.
Roda depois de bom_total.py:  python3 custos_pdf.py   (usa o Chromium do Playwright, via node)"""
import html
import os
import re
import subprocess

AQUI = os.path.dirname(os.path.abspath(__file__))


def inline(t):
    t = html.escape(t)
    t = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', t)
    return re.sub(r'`(.+?)`', r'<code>\1</code>', t)


def md_para_html(md):
    out, tabela = [], []

    def fecha():
        if tabela:
            linhas = [l for l in tabela if not re.match(r'^\|[-|\s]+\|$', l)]
            cel = lambda l: [c.strip() for c in l.strip('|').split('|')]
            out.append('<table><tr>' + ''.join(f'<th>{inline(c)}</th>' for c in cel(linhas[0])) + '</tr>')
            for l in linhas[1:]:
                out.append('<tr>' + ''.join(f'<td>{inline(c)}</td>' for c in cel(l)) + '</tr>')
            out.append('</table>')
            tabela.clear()
    for l in md.splitlines():
        if l.startswith('|'):
            tabela.append(l)
            continue
        fecha()
        if l.startswith('## '):
            out.append(f'<h2>{inline(l[3:])}</h2>')
        elif l.startswith('# '):
            out.append(f'<h1>{inline(l[2:])}</h1>')
        elif l.strip():
            out.append(f'<p>{inline(l)}</p>')
    fecha()
    return '\n'.join(out)


def main():
    corpo = md_para_html(open(os.path.join(AQUI, 'BOM_TOTAL.md'), encoding='utf-8').read())
    doc = f"""<!doctype html><html><head><meta charset="utf-8"><style>
@page {{ size: A4; margin: 13mm 12mm; }}
body {{ font-family: 'DejaVu Sans', Arial, sans-serif; font-size: 8.8pt; color: #17201b; }}
h1 {{ font-size: 15pt; margin: 0 0 4px; }} h2 {{ font-size: 11pt; color: #0f6b4f; margin: 14px 0 4px; }}
p {{ margin: 3px 0; color: #3a463f; }} code {{ font-size: 8pt; }}
table {{ width: 100%; border-collapse: collapse; }} tr {{ page-break-inside: avoid; }}
th {{ text-align: left; font-size: 7.8pt; color: #5d6a62; border-bottom: 1.2px solid #17201b; padding: 2px 4px; }}
td {{ border-bottom: 0.6px solid #d7ded8; padding: 3px 4px; vertical-align: top; }}
td:last-child, th:last-child {{ text-align: right; white-space: nowrap; }}
</style></head><body>{corpo}</body></html>"""
    h = os.path.join(AQUI, '_custos.html')
    open(h, 'w', encoding='utf-8').write(doc)
    saida = os.path.join(AQUI, 'CUSTOS.pdf')
    js = ("const {chromium}=require('playwright');(async()=>{const b=await chromium.launch();"
          "const p=await b.newPage();await p.goto('file://'+process.argv[1]);"
          "await p.pdf({path:process.argv[2],format:'A4',preferCSSPageSize:true});await b.close();})();")
    subprocess.run(['node', '-e', js, h, saida], check=True)
    os.remove(h)
    print('salvo:', saida)


if __name__ == '__main__':
    main()
