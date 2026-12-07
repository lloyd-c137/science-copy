"""Exercise the actual HTTP contract against an isolated SQLite store."""
import base64
from contextlib import closing
import json
import tempfile
import threading
import unittest
import uuid
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch
from proposal_app import server
from proposal_app.test_research_fixtures import ResearchHTTP


class ServiceFlow(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.srv = server.serve(Path(self.temp.name) / "test.sqlite3",0)
        worker = threading.Thread(target=self.srv.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.base = f"http://127.0.0.1:{self.srv.server_port}"
        self.student = self.login("student")
        self.teacher = self.login("teacher")
        self.other = self.login("student2")
        roster = self.api("/home",self.teacher)
        activity = self.api("/activities",self.teacher,dict(title="校园研究",requirements="解释本人的研究选择",deadline="2027-01-20",student_ids=[p["id"] for p in roster["students"]]))
        self.aid=activity["id"]
        self.pid=next(p["id"] for p in self.api("/home",self.student)["projects"] if p["activity_id"]==self.aid)
        self.path="/projects/"+self.pid
        self.api(self.path+"/workspace",self.student,{"parent":str(Path(self.temp.name)/"student-projects")})

    def api(self,path,auth=None,body=None,expect=200):
        headers={"Content-Type":"application/json"}
        if auth:
            if auth.startswith("cookie:"): headers["Cookie"]="coach_session="+auth[7:]
            else: headers["Authorization"]="Bearer "+auth
        req=Request(self.base+"/api"+path,headers=headers,data=json.dumps(body).encode() if body is not None else None)
        try:
            res=urlopen(req)
        except HTTPError as err:
            res=err
        with res:
            raw=res.read()
            self.assertEqual(res.status,expect,raw[:1000])
            return json.loads(raw) if res.headers.get_content_type()=="application/json" else raw

    def login(self,name):
        return self.api("/login",body=dict(username=name,password="yanjiu123"))["token"]

    def test_project_files_are_read_only_and_account_scoped(self):
        card=self.api(self.path,self.student)
        root=self.srv.workspaces.visible(card['student_id'],self.pid)
        note=root/'我的笔记'/'私有观察.md';note.write_text('我的猜想：先比较改错时间。','utf-8')
        before=note.read_bytes()
        found=self.api(self.path+'/search-project-files',self.student,{'query':'改错'})
        self.assertEqual(found['files'][0]['path'],'我的笔记/私有观察.md')
        read=self.api(self.path+'/read-project-file',self.student,{'path':found['files'][0]['path']})
        self.assertEqual(read['text'],before.decode())
        self.api(self.path+'/search-project-files',self.other,{},404)
        self.api(self.path+'/read-project-file',self.student,{'path':'.coach/project.json'},422)
        self.assertEqual(note.read_bytes(),before)
        self.assertEqual(self.api(self.path,self.student)['version'],card['version'])

    def save(self,card,step,data,complete=True,expect=200,**other):
        b=dict(workflow_version="tanyue-v1",version=card["version"],requirement_version=card["activity"]["version"],confirmed=True,request_id=uuid.uuid4().hex,step=step,data=data,complete=complete)
        b.update(other)
        return self.api(self.path+"/progress","cookie:"+self.student,b,expect)

    def test_sources_are_private_shared_with_teacher_and_retry_safe(self):
        body=dict(title='测试材料',url='https://example.org/paper',help='支持比较方法',limit='不能直接外推',request_id='source-1')
        self.api(self.path+'/sources',self.other,body,404)
        self.api(self.path+'/sources',self.teacher,body,403)
        self.api(self.path+'/sources',self.student,body)
        self.api(self.path+'/sources',self.student,dict(body,help='更新方法说明',request_id='source-2'))
        self.api(self.path+'/sources',self.student,body)
        card=self.api(self.path,self.teacher)
        self.assertEqual(card['materials'][0]['help'],'更新方法说明')
        self.assertEqual(len(card['reading_items']['files']),1)
        self.assertIn('required_judgment',card['teaching_brief'])
        self.api(self.path+'/sources',self.student,dict(body,help='编号冲突'),422)

    def test_folder_picker_releases_database_write_lock(self):
        entered=threading.Event();release=threading.Event();result=[]
        def pick(user):
            entered.set();release.wait(5);return ''
        with patch.object(self.srv.workspaces,'pick',side_effect=pick):
            worker=threading.Thread(target=lambda:result.append(self.api(self.path+'/pick-folder',self.student,{})))
            worker.start();self.assertTrue(entered.wait(2))
            try:
                with closing(server.connect(self.srv.db_path)) as connection:
                    connection.execute('PRAGMA busy_timeout=300')
                    connection.execute('BEGIN IMMEDIATE')
                    connection.rollback()
            finally:
                release.set();worker.join(3)
            self.assertEqual(result,[{'path':''}])

    def test_new_unconfigured_project_rejects_archive_only_writes(self):
        card=self.api(self.path,self.student)
        fresh=self.api(self.path+'/reset',self.student,{'version':card['version'],'confirmed':True})
        self.api('/projects/'+fresh['id']+'/sources',self.student,
                 dict(title='模拟文章',url='https://example.org/paper',help='待保存',limit='无',request_id='no-folder'),409)

    def test_personal_access_and_stale_writes(self):
        self.api(self.path,self.other,expect=404)
        self.api(self.path+"/comments",self.other,{"text":"越权","step":1},404)
        p=self.api(self.path,self.student)
        p=self.save(p,1,{"origin":"我昨天又迟到了"},complete=False,expect=200)
        self.assertEqual(p['current_step'],1)
        self.save(p,1,{"origin":"两个路口等灯时间不同"},complete=True,confirmed=False,expect=409)
        req=dict(workflow_version="tanyue-v1",requirement_version=p["activity"]["version"],step=1,data={"origin":"我昨天又迟到了"},complete=False,confirmed=False,version=p['version'],request_id="once")
        a=self.api(self.path+"/progress",self.student,req)
        b=self.api(self.path+"/progress",self.student,req)
        self.assertEqual(a["result_id"],b["result_id"])
        self.assertEqual(b["version"],p["version"]+1)
        self.api(self.path+"/progress",self.student,dict(req,request_id="other"),409)
        self.api(self.path+"/progress",self.student,dict(req,data={"origin":"另一件事"}),409)
        self.api("/activities/"+self.aid,self.teacher,dict(version=1,title="校园研究",requirements="新标准",deadline="2027-01-20"))
        self.save(p,1,{"origin":"等待补查"},False,409)
        old=self.api(self.path+"/versions/1",self.student)
        self.assertEqual(old["activity"]["requirements"],"解释本人的研究选择")

    def test_reset_isolated_project_and_rejects_old_conversation(self):
        card=self.save(self.api(self.path,self.student),1,{"origin":"这是一份需要清空的观察"},False)
        card=self.api(self.path+"/files",self.student,dict(version=card["version"],request_id="reset-file",name="记录.txt",content_base64=base64.b64encode(b"original").decode()))
        old_file=card["files"][0]["id"]
        before_other=self.api("/home",self.other)["projects"]
        payload=dict(version=card["version"],confirmed=True)
        self.api(self.path+"/reset",self.other,payload,404)
        self.api(self.path+"/reset",self.teacher,payload,403)
        self.api(self.path+"/reset",self.student,dict(payload,confirmed=False),422)
        self.api(self.path+"/reset",self.student,dict(payload,version=0),409)
        fresh=self.api(self.path+"/reset",self.student,payload)
        self.assertNotEqual(fresh["id"],self.pid)
        self.assertEqual(fresh["current_step"],1)
        self.assertTrue(all(not s["data"] for s in fresh["steps"]))
        self.assertFalse(fresh["files"] or fresh["comments"] or fresh["history"] or fresh["review"])
        self.assertEqual(fresh["activity"]["requirements"],card["activity"]["requirements"])
        self.api(self.path,self.student,expect=404)
        self.api(self.path+"/progress",self.student,dict(version=card["version"],confirmed=True,step=1,complete=False,data={"origin":"旧会话晚到的保存"}),404)
        self.api("/files/"+old_file,self.student,expect=404)
        self.assertEqual(self.api("/home",self.other)["projects"],before_other)
        self.assertEqual(self.api('/projects/'+fresh['id']+'/discussions',self.student)['conversations'],[])
        self.assertEqual(self.api('/projects/'+fresh['id']+'/coach',self.student)['status'],'idle')

    def test_coach_launch_uses_authenticated_project(self):
        self.api(self.path+"/coach",body={},expect=401)
        self.api(self.path+"/coach",self.other,{},404)
        self.api(self.path+"/coach",self.teacher,{},403)
        with patch.object(self.srv.coach_launcher,"start",return_value={"status":"starting"}) as start:
            self.assertEqual(self.api(self.path+"/coach",self.student,{"student_id":"U3"}),{"status":"starting"})
            user, card, origin, token = start.call_args.args
            self.assertEqual(user["id"], card["student_id"])
            self.assertEqual(card["id"],self.pid)
            self.assertEqual(origin,self.base)
            self.assertEqual(self.api(self.path,token)["id"],self.pid)
        self.assertEqual(self.api(self.path+"/coach",self.student),{"status":"idle"})

    def test_evidence_and_review_loop(self):
        flow=ResearchHTTP(self)
        flow.stage_a();flow.stage_b();flow.stage_c();flow.stage_d()
        p=flow.card
        upload=dict(name="两次试测.csv",content_base64=base64.b64encode(b"x,y\n1,2").decode(),request_id="file_once",version=p["version"])
        p=self.api(self.path+"/files",self.student,upload)
        self.assertEqual(p["result_id"],self.api(self.path+"/files",self.student,upload)["result_id"])
        self.assertEqual(len(p["files"]),1)
        file=p["files"][0]
        self.api("/files/"+file["id"],self.other,expect=404)
        self.assertEqual(self.api("/files/"+file["id"],self.teacher),b"x,y\n1,2")
        flow.card=p;flow.stage_e()
        flow.progress(6)
        state=self.api(f"/v2/projects/{self.pid}/context",self.student)
        branch=state['branches'][0]
        self.assertEqual('COMPLETED',branch['status'])
        self.assertEqual('APPROVED',branch['stages'][-1]['status'])
        self.api(self.path+'/review',self.teacher,{'decision':'approve'},409)

    def test_workflow_requires_student_reflection_and_teacher_review_only(self):
        flow=ResearchHTTP(self)
        request_path=f"/v2/projects/{self.pid}/requests"
        self.api(request_path,'cookie:'+self.student,{'kind':'STAGE_ADVANCE','branch_id':flow.t.api(f"/v2/projects/{self.pid}/context",self.student)['active_branch']['id'],'reflection':''},422)
        flow.progress(1,{'summary':'仅用于推进状态的合成反思'})
        state=self.api(f"/v2/projects/{self.pid}/context",self.student)
        branch=state['active_branch']
        self.assertEqual('APPROVED',next(s['status'] for s in branch['stages'] if s['stage']==f"{self.aid}-A"))
        self.assertEqual(f"{self.aid}-B",branch['current_stage'])

    def test_review_preparation_and_personal_confirmation(self):
        flow=ResearchHTTP(self)
        flow.write('research-objects',{'objects':[dict(id='question',kind='question',expected_revision=0,content=dict(wording='怎样避免误解？',question_type='open',importance='保留原意'))]})
        self.assertFalse(flow.card['research']['review_readiness']['prepared'])
        state=self.api(f"/v2/projects/{self.pid}/context",self.student)
        failure=self.api(f"/v2/projects/{self.pid}/requests",'cookie:'+self.student,{'kind':'STAGE_ADVANCE','branch_id':state['active_branch']['id'],'reflection':''},422)
        self.assertIn('反思',failure['error'])
        flow.write('research-objects',{'objects':[dict(id='curiosity',kind='curiosity',expected_revision=0,content=dict(observation='学生转述',why_care='避免误解',student_quote_ref='observation'))]})
        flow.write('progress',dict(step=1,complete=False,confirmed=False,workflow_version='tanyue-v1',data=dict(summary='已有讨论',selection_reason='保留原意')))
        self.assertTrue(flow.card['research']['review_readiness']['prepared'])
        self.assertFalse(flow.card['research']['review_readiness']['confirmed'])
        record=dict(target_object_id='question',expected_revision=1,text='核对问题',reason='整理已有讨论')
        flow.write('quality',dict(kind='proposal',record=record))
        old=flow.card['quality']['records'][-1]['id']
        flow.write('quality',dict(kind='proposal',record=dict(record,text='核对最新问题',supersedes_proposals=[old])))
        self.assertEqual(flow.card['quality']['records'][-2]['status'],'superseded')
        latest=flow.card['quality']['records'][-1]['id']
        flow.write('quality-decision',dict(record_id=latest,decision='accepted',reason='我的判断',confirmed=True),expect=403)
        flow.write('quality-decision',dict(record_id=latest,decision='accepted',reason='我的判断',confirmed=True),web=True)
        flow.confirm('curiosity')
        self.assertTrue(flow.card['research']['review_readiness']['confirmed'])
        flow.progress(1,dict(summary='学生核对后的成果',selection_reason='我选择继续'))
        state=self.api(f"/v2/projects/{self.pid}/context",self.student)
        self.assertEqual(f"{self.aid}-B",state['active_branch']['current_stage'])

    def test_coach_cannot_approve_dynamic_stage_and_stale_session_is_rejected(self):
        flow=ResearchHTTP(self)
        flow.obj('curiosity','curiosity',dict(observation='现象',why_care='关心',student_quote_ref='observation'))
        flow.obj('question','question',dict(wording='问法',question_type='open',importance='原因'))
        with patch.object(self.srv.coach_launcher,'start',return_value={'status':'starting'}) as start:
            self.api(self.path+'/coach',self.student,{})
            token=start.call_args.args[3]
        p=flow.card
        self.api(self.path+'/research-recheck',self.student,dict(object_id='question',expected_revision=2,reason='不能由Bearer替本人复核'),403)
        body=dict(version=p['version'],requirement_version=1,request_id='coach-complete',workflow_version='tanyue-v1',step=1,complete=True,confirmed=True,data={'summary':'合成完成','selection_reason':'本人已选'})
        self.api(self.path+'/progress',token,body,403)
        self.api(self.path+'/progress','cookie:'+self.student,body,409)
        state=self.api(f"/v2/projects/{self.pid}/context",self.student)
        request=self.api(f"/v2/projects/{self.pid}/requests",'cookie:'+self.student,{
            'kind':'STAGE_ADVANCE','branch_id':state['active_branch']['id'],'reflection':'本人确认本阶段记录。'})
        self.api(f"/v2/review-requests/{request['id']}",'cookie:'+self.teacher,{'decision':'APPROVED'})
        self.api(self.path+'/research-objects',token,{'objects':[]},409)
    def test_completed_branch_does_not_reopen_from_legacy_activity_edits(self):
        flow=ResearchHTTP(self);p=flow.ready()
        unchanged=self.api('/activities/'+self.aid,self.teacher,dict(version=1,title='校园研究',requirements='解释本人的研究选择',deadline='2027-01-20'))
        self.assertEqual(unchanged['version'],1)
        self.assertEqual(self.api(self.path,self.student)['version'],p['version'])
        self.api('/activities/'+self.aid,self.teacher,dict(version=1,title='校园研究',requirements='须追加独立条件核对',deadline='2027-01-20'))
        state=self.api(f"/v2/projects/{self.pid}/context",self.student)
        self.assertEqual('COMPLETED',next(b['status'] for b in state['branches'] if b['id']==state['branches'][0]['id']))
        self.api(self.path+'/review',self.teacher,{'decision':'approve'},409)

    def test_topic_change_preserves_material_and_original_reason(self):
        flow=ResearchHTTP(self);flow.stage_a()
        p=self.api(self.path+"/comments",self.teacher,dict(step=2,text="哪项结果会改变你明早的选择？"))
        version=p['version'];flow.card=p
        self.api(self.path+'/revise',self.student,dict(title='绕过对象确认',reason='不应生效',confirmed=True,request_id='bad-revise',version=version),422)
        p=flow.confirm('question',patch={'set':{'wording':'哪条路线的到校时间更稳定？'},'remove':[]})
        self.assertEqual(p['current_step'],1);self.assertEqual(p['comments'][0]['step'],2)
        old=self.api(self.path+'/versions/'+str(version),self.student)
        question=next(o for o in old['research']['objects'] if o['id']=='question')
        self.assertEqual(question['content']['wording'],'近路更稳定吗？')
        current=next(o for o in p['research']['objects'] if o['id']=='question')
        self.assertEqual(current['content']['wording'],'哪条路线的到校时间更稳定？')
        self.assertEqual(p['quality']['records'][-1]['decision_reason'],'合成测试：本人核对依据后选择')


if __name__=="__main__":
    unittest.main()
