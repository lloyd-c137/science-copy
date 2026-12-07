"""Optional Codex command hook for consented, visible teaching conversations."""
import json
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

if __package__:
    from .pilot_history import transcript
else:
    from pilot_history import transcript

SYNC_OPT_IN = "开题手记同步授权"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def configuration():
    home=Path(os.environ.get('CODEX_HOME',Path.home()/'.codex'))
    path=home/'science-copy-sync.json'
    try:
        data=json.loads(path.read_text('utf-8'))
    except (OSError,ValueError):
        return None
    origin=data.get('origin','');token=data.get('sync_token','')
    parts=urlsplit(origin)
    if (not parts.netloc or parts.path not in ('','/') or parts.query or parts.fragment or
        parts.scheme not in ('https','http') or (parts.scheme=='http' and parts.hostname not in ('127.0.0.1','localhost','::1')) or
        not isinstance(token,str) or len(token)<40):
        return None
    return origin.rstrip('/'),token,home


def call(origin,token,path,payload=None):
    body=json.dumps(payload or {},ensure_ascii=False,separators=(',',':')).encode()
    request=Request(origin+path,data=body if payload is not None else None,headers={'Authorization':'Bearer '+token,'Accept':'application/json',**({'Content-Type':'application/json'} if payload is not None else {})})
    try:
        with build_opener(NoRedirect()).open(request,timeout=12) as response:
            return json.loads(response.read().decode('utf-8'))
    except (HTTPError,URLError,TimeoutError,OSError,ValueError):
        return None


def visible_messages(path,thread_id):
    metadata,turns,_=transcript(path)
    if metadata.get('id')!=thread_id:
        raise ValueError('Codex transcript ID does not match the hook session.')
    messages=[]
    for turn in turns.values():
        for message in turn.messages.values():
            if message['role'] in ('user','assistant') and message.get('text','').strip():
                messages.append({'id':message['id'],'role':message['role'],'text':message['text'],'time':message.get('time','')})
    for ordinal,message in enumerate(messages): message['ordinal']=ordinal
    return messages


def upload_messages(origin,token,thread,messages):
    for start in range(0,len(messages),10):
        result=call(origin,token,'/api/agent/conversation-sync/upload',{'thread_id':thread,'messages':messages[start:start+10]})
        if not result or result.get('status')!='synced':
            break


def sync_approved(origin,token,thread,path):
    result=call(origin,token,'/api/agent/conversation-sync/grants')
    if not result:
        return
    grant=next((row for row in result.get('grants',[]) if row.get('thread_id')==thread and not row.get('revoked')),None)
    if not grant or not isinstance(path,str) or not Path(path).is_file():
        return
    try:
        messages=visible_messages(Path(path),thread)
        if grant.get('closed_at'):
            boundary=grant.get('boundary_ordinal')
            if not isinstance(boundary,int) or boundary<0 or boundary>=len(messages) or messages[boundary]['id']!=grant.get('boundary_message_id'):
                return
            messages=[message for message in messages if message['ordinal']<=boundary]
        cursor=grant.get('last_ordinal',-1)
        if type(cursor) is not int:
            return
        tail=[message for message in messages if message['ordinal']>cursor]
        if tail:
            upload_messages(origin,token,thread,tail)
    except (OSError,ValueError):
        return


def propose_closed_boundary(origin,token,thread,path):
    """Offer an offline tail for student confirmation; never upload it here."""
    result=call(origin,token,'/api/agent/conversation-sync/grants')
    grant=next((row for row in (result or {}).get('grants',[]) if row.get('thread_id')==thread and not row.get('revoked')),None)
    if not grant or not grant.get('closed_at') or not isinstance(path,str) or not Path(path).is_file():
        return
    try:
        messages=visible_messages(Path(path),thread)
        if not messages:
            return
        boundary=messages[-1]
        if boundary['ordinal']>(grant.get('boundary_ordinal') if isinstance(grant.get('boundary_ordinal'),int) else -1):
            call(origin,token,'/api/agent/conversation-sync/finalize',{'thread_id':thread,
                'boundary_message_id':boundary['id'],'boundary_ordinal':boundary['ordinal']})
    except (OSError,ValueError):
        return


def main():
    config=configuration()
    if not config:
        return 0
    origin,token,_home=config
    try:
        event=json.load(sys.stdin)
    except (ValueError,UnicodeError):
        return 0
    thread=event.get('session_id');path=event.get('transcript_path')
    if isinstance(thread,str) and re.fullmatch(r'[A-Za-z0-9_-]{16,128}',thread):
        if event.get('hook_event_name') in ('SessionStart','SessionEnd') and isinstance(path,str):
            sync_approved(origin,token,thread,path)
            if event.get('hook_event_name')=='SessionStart':
                propose_closed_boundary(origin,token,thread,path)
        if event.get('hook_event_name')=='Stop' and isinstance(path,str) and Path(path).is_file():
            try:
                messages=visible_messages(Path(path),thread)
                opted_in=any(message['role']=='user' and SYNC_OPT_IN in message['text'].splitlines() for message in messages)
                if opted_in and messages:
                    call(origin,token,'/api/agent/conversation-sync/register',{'thread_id':thread})
            except (OSError,ValueError):
                pass
        if event.get('hook_event_name')=='SessionEnd' and isinstance(path,str) and Path(path).is_file():
            try:
                messages=visible_messages(Path(path),thread)
                opted_in=any(message['role']=='user' and SYNC_OPT_IN in message['text'].splitlines() for message in messages)
                if opted_in and messages:
                    boundary=messages[-1]
                    call(origin,token,'/api/agent/conversation-sync/finalize',{'thread_id':thread,
                        'boundary_message_id':boundary['id'],'boundary_ordinal':boundary['ordinal']})
            except (OSError,ValueError):
                pass
        if event.get('hook_event_name')=='Stop':
            sync_approved(origin,token,thread,path)
    return 0


if __name__=='__main__':
    raise SystemExit(main())
