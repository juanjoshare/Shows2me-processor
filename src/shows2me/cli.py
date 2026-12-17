from __future__ import annotations
import argparse, json, os, sys, yaml
from dotenv import load_dotenv
from .connectors import CONNECTORS
from .store import Store

def load_config(path):
    with open(path,encoding="utf-8") as f: return yaml.safe_load(f) or {"sources":[]}

def source_is_approved(config):
    return config.get("enabled") is True and config.get("approved") is True and config.get("terms_reviewed") is True

def run_ingestion():
    dsn=os.getenv("DATABASE_URL")
    if not dsn: raise RuntimeError("DATABASE_URL is required")
    store=Store(dsn)
    summary={"sources":0,"skipped":0,"fetched":0,"inserted":0,"updated":0,"duplicates":0,"errors":0}
    try:
        sources=store.list_ingestion_sources()
        summary["sources"]=len(sources)
        for cfg in sources:
            sidrow=store.conn.execute("select id from shows2me.sources where source_key=%s",(cfg["key"],)).fetchone()
            sid=sidrow["id"]; rid=store.start_run(sid)
            fetched=inserted=updated=duplicates=errors=0
            try:
                cls=CONNECTORS.get(cfg["connector"])
                if not cls: raise ValueError(f"Unknown connector: {cfg['connector']}")
                records=cls(cfg).fetch(); fetched=len(records)
                for record in records:
                    try:
                        outcome=store.ingest(record)
                        if outcome=="inserted": inserted+=1
                        elif outcome=="updated": updated+=1
                        else: duplicates+=1
                    except Exception as exc:
                        errors+=1; print(f"[event-error] {record.title}: {exc}",file=sys.stderr)
                status="partial" if errors else "success"
                store.finish_run(rid,status=status,fetched=fetched,inserted=inserted,updated=updated,duplicates=duplicates,errors=errors)
                store.mark_source_result(cfg["key"],status)
            except Exception as exc:
                errors+=1
                store.finish_run(rid,status="failed",fetched=fetched,errors=errors,error_message=str(exc)[:2000])
                store.mark_source_result(cfg["key"],"failed",str(exc))
                print(f"[source-error] {cfg.get('key')}: {exc}",file=sys.stderr)
            summary["fetched"]+=fetched; summary["inserted"]+=inserted; summary["updated"]+=updated
            summary["duplicates"]+=duplicates; summary["errors"]+=errors
    finally: store.close()
    print(json.dumps(summary,ensure_ascii=False))
    return 1 if summary["errors"] else 0

def main():
    load_dotenv()
    p=argparse.ArgumentParser(prog="shows2me"); sub=p.add_subparsers(dest="command",required=True)
    ingest=sub.add_parser("ingest",help="Ingest sources approved in the Supabase source registry")
    sync=sub.add_parser("sync-sources",help="Bootstrap source metadata from YAML without changing DB approvals")
    sync.add_argument("--config",default="config/sources.yaml")
    cleanup=sub.add_parser("cleanup"); cleanup.add_argument("--dry-run",action="store_true",default=True); cleanup.add_argument("--confirm",action="store_true")
    sub.add_parser("doctor",help="Check Supabase connectivity and required schema")
    preview=sub.add_parser("preview",help="Preview a source without writing to Supabase")
    preview.add_argument("--config",default="config/sources.yaml"); preview.add_argument("--source-key",required=True); preview.add_argument("--limit",type=int,default=10)
    a=p.parse_args()
    if a.command=="ingest": return run_ingestion()
    if a.command=="sync-sources":
        dsn=os.getenv("DATABASE_URL")
        if not dsn: raise RuntimeError("DATABASE_URL is required")
        cfg=load_config(a.config); store=Store(dsn)
        try:
            result=store.sync_source_catalog(cfg.get("sources",[])); print(json.dumps(result))
        finally: store.close()
        return 0
    if a.command=="preview":
        cfg=load_config(a.config); source=next((x for x in cfg.get("sources",[]) if x.get("key")==a.source_key),None)
        if not source: raise RuntimeError(f"Source key not found: {a.source_key}")
        cls=CONNECTORS.get(source["connector"])
        if not cls: raise RuntimeError(f"Unknown connector: {source['connector']}")
        connector=cls(source)
        if hasattr(connector,"inspect"): records,diagnostics=connector.inspect()
        else: records=connector.fetch(); diagnostics={}
        print(json.dumps({"source":a.source_key,"fetched":len(records),"diagnostics":diagnostics,"sample":[
          {"title":x.title,"start_at":x.start_at.isoformat() if x.start_at else None,"event_type":x.event_type,
           "locality":x.venue.locality if x.venue else None,"venue":x.venue.name if x.venue else None,
           "image_url":x.image_url,"source_url":x.source_url} for x in records[:max(0,a.limit)]]},ensure_ascii=False,indent=2))
        return 0
    dsn=os.getenv("DATABASE_URL")
    if not dsn: raise RuntimeError("DATABASE_URL is required")
    store=Store(dsn)
    try:
        if a.command=="doctor":
            result=store.doctor(); print(result)
            keys=("events_table","occurrences_table","sources_table","tombstones_table","source_approval_column")
            return 0 if all(result.get(k) for k in keys) else 2
        result=store.cleanup(dry_run=not a.confirm); print(result)
    finally: store.close()
    return 0

if __name__=="__main__": raise SystemExit(main())
