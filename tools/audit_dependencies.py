"""Check installed Python package versions against OSV before signing a release."""
import importlib.metadata
import json
from pathlib import Path
import sys
import urllib.request


def main():
    packages=sorted({(d.metadata['Name'],d.version) for d in importlib.metadata.distributions()})
    queries=[{'package':{'name':name,'ecosystem':'PyPI'},'version':version} for name,version in packages]
    results=[]
    for offset in range(0,len(queries),100):
        batch=queries[offset:offset+100]
        request=urllib.request.Request('https://api.osv.dev/v1/querybatch',
            data=json.dumps({'queries':batch}).encode(),headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(request,timeout=45) as response:
            result=json.load(response)['results']
        if len(result)!=len(batch): raise RuntimeError('Incomplete advisory response.')
        for package,entry in zip(batch,result):
            if entry.get('next_page_token'): raise RuntimeError('Advisory results require further review.')
            results.append({'package':package,'advisories':[v['id'] for v in entry.get('vulns',[])]})
    folder=Path(__file__).resolve().parents[1]/'output'
    folder.mkdir(exist_ok=True)
    (folder/'DEPENDENCY_AUDIT.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
    found=[r for r in results if r['advisories']]
    if found:
        for row in found: print(row['package'],row['advisories'])
        raise RuntimeError('Known Python package advisories found. Review output/DEPENDENCY_AUDIT.json before release.')
    print(f'OSV reported no matching advisories for {len(packages)} installed Python packages.')
    print('This does not cover unindexed vulnerabilities or all bundled native libraries.')


if __name__=='__main__':
    try: main()
    except Exception as exc:
        print('DEPENDENCY AUDIT FAILED:',exc,file=sys.stderr)
        sys.exit(1)
