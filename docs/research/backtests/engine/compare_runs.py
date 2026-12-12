"""Print Markdown for two or more Round 1 compatible metrics.json files."""
import argparse
import json
from pathlib import Path


def compare(paths, metric='final_cny', side='delta'):
    tables = []
    labels = []
    for i,path in enumerate(paths,1):
        groups = json.loads(path.read_text(encoding='utf8'))['groups']
        tables.append({(g['regime'],g['preset']):g['summary'][side][metric] for g in groups})
        labels.append(f'{i}. {path.parent.name}/{path.name}'.replace('|','\\|'))
    yield f'## {side} · {metric} (P10 / P50 / P90)'
    yield ''
    yield '|Regime|Preset|'+'|'.join(labels)+'|'
    yield '|---|---|'+'---:|'*len(paths)
    for key in dict.fromkeys(k for table in tables for k in table):
        cells = [' / '.join(f'{table[key][q]:,.6f}' for q in ('P10','P50','P90'))
                 if key in table else '—' for table in tables]
        yield '|'+'|'.join([*key,*cells])+'|'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('paths',type=Path,nargs='+')
    parser.add_argument('--metric',default='final_cny')
    parser.add_argument('--side',choices=['strategy','pure','delta'],default='delta')
    args = parser.parse_args()
    if len(args.paths)<2:
        parser.error('provide at least two metrics.json files')
    print('\n'.join(compare(args.paths,args.metric,args.side)))
