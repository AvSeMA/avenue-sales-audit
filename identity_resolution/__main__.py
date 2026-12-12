"""Offline dry-run of approved, complete synthetic or isolated snapshot JSON."""
import argparse
import json
import os
from .normalizer import crm,pbx,phone
from .matcher import resolve,metrics


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--dry-run',action='store_true',required=True)
    source=p.add_mutually_exclusive_group(required=True)
    source.add_argument('--input')
    source.add_argument('--database',action='store_true',help='Read-only database snapshot using DATABASE_URL')
    p.add_argument('--excluded-gateways',default=os.getenv('ONLINEPBX_EXCLUDED_GATEWAYS',''),help='Prefer ONLINEPBX_EXCLUDED_GATEWAYS environment configuration')
    p.add_argument('--tolerance-seconds',type=int,default=60)
    args=p.parse_args()
    try:
        excluded={phone(x) for x in args.excluded_gateways.split(',')}
        if None in excluded or len(excluded)!=3: raise ValueError('invalid gateway configuration')
        diagnostics={}
        if args.database:
            from .reader import read_database
            cs,ps,diagnostics=read_database(os.environ['DATABASE_URL'])
        else:
            with open(args.input,encoding='utf-8') as f: data=json.load(f)
            if data.get('complete_snapshot') is not True: raise ValueError('incomplete snapshot')
            cs,ps=data['crm'],data['pbx']
        report=metrics(resolve([crm(x) for x in cs],[pbx(x) for x in ps],excluded=excluded,tolerance_seconds=args.tolerance_seconds))
        report.update(diagnostics)
        report['scope']='observed_database_rows' if args.database else 'supplied_snapshot'
        report['coverage_complete']=not report['unknown_gateway'] and not any(diagnostics.values())
        print(json.dumps(report,sort_keys=True))
    except Exception:
        p.exit(2,'Invalid or incomplete input; no records written.\n')

if __name__=='__main__': main()
