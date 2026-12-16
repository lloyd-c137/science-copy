"""High-signal service tests for v2 migration and state transitions."""
from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from . import server, v2_platform, research_store


class V2Platform(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'v2.sqlite'
        server.init_db(self.path)
        self.conn=server.connect(self.path)
        self.addCleanup(self.conn.close)
        self.teacher={'id':'U1','role':'teacher'}
        self.student={'id':'U2','role':'student'}
        self.project=self.conn.execute("SELECT id FROM projects WHERE student='U2'").fetchone()['id']
        self.ctx=v2_platform.context(self.conn,self.student,self.project)
        self.branch=self.ctx['active_branch']['id']

    def call(self,user,method,path,body=None,**kwargs):
        return v2_platform.handle(self.conn,user,method,path,body or {},**kwargs)

    def test_legacy_migration_is_repeatable_and_not_fake_approval(self):
        research_store.save_object(self.conn,{'id':'legacy-object','project_id':self.project,'revision':1,'kind':'note','status':'draft','content':{'text':'保留的旧记录'}},0)
        self.conn.execute('DELETE FROM v2_stage_instances')
        self.conn.execute('DELETE FROM v2_branches')
        self.conn.execute("UPDATE v2_meta SET value='1' WHERE key='schema_version'")
        v2_platform.migrate(self.conn)
        self.assertEqual('保留的旧记录',research_store.get(self.conn,self.project,'legacy-object')['content']['text'])
        count=self.conn.execute('SELECT count(*) FROM v2_branches').fetchone()[0]
        v2_platform.migrate(self.conn)
        self.assertEqual(count,self.conn.execute('SELECT count(*) FROM v2_branches').fetchone()[0])
        branch=self.conn.execute('SELECT id FROM v2_branches WHERE project=?',(self.project,)).fetchone()['id']
        states=self.conn.execute('SELECT status,legacy_state FROM v2_stage_instances WHERE branch=?',(branch,)).fetchall()
        self.assertTrue(all(row['status']=='IN_PROGRESS' for row in states))
        self.assertIn(states[0]['legacy_state'],('current','student_complete',None))

    def test_review_state_branch_and_versioned_worksheet_share_service(self):
        branch=v2_platform._branch(self.conn,self.student,self.branch)
        current=v2_platform._current(self.conn,branch)
        with self.assertRaises(PermissionError):
            self.call(self.student,'POST',f'/api/v2/projects/{self.project}/requests',
                      {'kind':'STAGE_ADVANCE','branch_id':self.branch,'reflection':'回顾本阶段'},agent=True)
        request=self.call(self.student,'POST',f'/api/v2/projects/{self.project}/requests',
                          {'kind':'STAGE_ADVANCE','branch_id':self.branch,'reflection':'我能说明证据边界。'})
        rejected=self.call(self.teacher,'POST',f"/api/v2/review-requests/{request['id']}",
                           {'decision':'REJECTED','reason':'依据不清','improvement':'补一条原始记录'})
        self.assertEqual('REJECTED',rejected['status'])
        self.assertEqual('IN_PROGRESS',v2_platform._current(self.conn,branch)['status'])
        request=self.call(self.student,'POST',f'/api/v2/projects/{self.project}/requests',
                          {'kind':'STAGE_ADVANCE','branch_id':self.branch,'reflection':'补充后重新申请。'})
        approved=self.call(self.teacher,'POST',f"/api/v2/review-requests/{request['id']}",{'decision':'APPROVED'})
        self.assertEqual('APPROVED',approved['status'])
        newctx=v2_platform.context(self.conn,self.student,self.project)
        self.assertEqual(6,len(newctx['active_branch']['stages']))
        stage=next(s for s in newctx['active_branch']['stages'] if s['stage']==newctx['active_branch']['current_stage'])
        aid=self.conn.execute('SELECT activity FROM projects WHERE id=?',(self.project,)).fetchone()['activity']
        template=self.call(self.teacher,'POST','/api/v2/worksheet-templates',{
            'activity_id':aid,'name':'观察记录','description':'记录亲自观察的数据',
            'schema':{'fields':[{'id':'note','label':'观察','type':'long_text','required':True}]},
            'stage_ids':[stage['stage']]})
        path=f"/api/v2/branches/{self.branch}/worksheets"
        first=self.call(self.student,'POST',path,{'stage_instance_id':stage['id'],'template_id':template['id'],'data':{'note':'实际观察'}})
        second=self.call(self.student,'POST',path,{'stage_instance_id':stage['id'],'template_id':template['id'],
            'worksheet_id':first['id'],'expected_revision':1,'data':{'note':'观察后补充'}})
        self.assertEqual(2,second['revision'])
        with self.assertRaises(RuntimeError):
            self.call(self.student,'POST',path,{'stage_instance_id':stage['id'],'template_id':template['id'],
                'worksheet_id':first['id'],'expected_revision':1,'data':{'note':'过期内容'}})
        # A derived branch receives an initial immutable snapshot, then writes into its own partition.
        source_card={'id':self.project,'_research_scope_id':self.project}
        research_store.save_object(self.conn,{'id':'branch-isolation','project_id':self.project,'revision':1,'kind':'note','status':'draft','content':{'value':'源分支'}},0,self.project)
        fork=self.call(self.student,'POST',f'/api/v2/projects/{self.project}/branches',
                       {'source_branch':self.branch,'stage_id':stage['stage'],'reason':'比较另一种研究解释'})
        done=self.call(self.teacher,'POST',f"/api/v2/review-requests/{fork['id']}",{'decision':'APPROVED'})
        self.assertEqual('APPROVED',done['status'])
        new_branch=next(b for b in v2_platform.context(self.conn,self.student,self.project)['branches'] if b['parent']==self.branch)
        branch_scope=f'{self.project}::branch::{new_branch["id"]}'
        self.assertEqual('源分支',research_store.get(self.conn,branch_scope,'branch-isolation')['content']['value'])
        research_store.save_object(self.conn,{'id':'branch-isolation','project_id':self.project,'revision':2,'kind':'note','status':'draft','content':{'value':'新分支'}},1,branch_scope)
        self.assertEqual('源分支',research_store.get(self.conn,self.project,'branch-isolation')['content']['value'])
        self.assertEqual('新分支',research_store.get(self.conn,branch_scope,'branch-isolation')['content']['value'])
        self.assertEqual(2,len(v2_platform.context(self.conn,self.student,self.project)['branches']))

    def test_active_context_reordering_and_roster_survive_restart(self):
        aid=self.conn.execute('SELECT activity FROM projects WHERE id=?',(self.project,)).fetchone()[0]
        path=f'/api/v2/activities/{aid}/stages'
        stages=self.call(self.teacher,'GET',path)
        self.call(self.teacher,'POST',path+'/'+stages[0]['id'],dict(stages[0],description='变化',requirements='补充出处'))
        self.call(self.teacher,'POST',path+'/'+stages[-1]['id'],dict(stages[-1],position=1))
        self.call(self.teacher,'POST',path+'/'+stages[2]['id'],dict(stages[2],enabled=False,position=3))
        current=v2_platform.context(self.conn,self.student,self.project)['active_branch']['stages']
        self.assertEqual('补充出处',current[0]['definition']['requirements'])
        self.assertEqual(stages[-1]['id'],current[1]['stage'])
        self.assertFalse(current[3]['definition']['enabled'])
        with self.assertRaises(ValueError):
            self.call(self.teacher,'POST',path+'/'+stages[0]['id'],dict(stages[0],enabled=False,version=2))
        feedback={'branch_id':self.branch,'content':'请标出数据来源'}
        self.call(self.teacher,'POST','/api/v2/feedback',feedback)
        self.assertEqual(feedback['content'],self.call(self.student,'GET','/api/v2/feedback',feedback)[0]['content'])
        self.conn.execute("DELETE FROM v2_activity_students WHERE student='U2'")
        v2_platform.migrate(self.conn)
        with self.assertRaises(PermissionError):
            v2_platform.context(self.conn,self.student,self.project)
        with self.assertRaises(PermissionError):
            self.call(self.student,'GET',f'/api/v2/skills/seed-{aid}-research-proposal-coach')

    def test_arbitrary_stage_stale_config_and_rollback_archive(self):
        aid=self.conn.execute('SELECT activity FROM projects WHERE id=?',(self.project,)).fetchone()['activity']
        custom=self.call(self.teacher,'POST',f'/api/v2/activities/{aid}/stages',{
            'name':'学生自定阶段','description':'新增的可配置阶段','requirements':'提供真实证据','position':1})
        current=v2_platform._current(self.conn,v2_platform._branch(self.conn,self.student,self.branch))
        request=self.call(self.student,'POST',f'/api/v2/projects/{self.project}/requests',{
            'kind':'STAGE_ADVANCE','branch_id':self.branch,'reflection':'说明我如何形成问题。'})
        self.call(self.teacher,'POST',f"/api/v2/activities/{aid}/stages/{custom['id']}",{
            'name':custom['name'],'description':'更新后的阶段说明','requirements':custom['requirements'],
            'position':1,'enabled':True,'version':custom['version']})
        self.assertEqual('REJECTED',self.conn.execute('SELECT status FROM v2_review_requests WHERE id=?',(request['id'],)).fetchone()['status'])
        # Re-submit against the active definition and advance into the arbitrary stage.
        self.call(self.student,'POST',f'/api/v2/projects/{self.project}/requests',{
            'kind':'STAGE_ADVANCE','branch_id':self.branch,'reflection':'已按更新要求重新核对。'})
        req=self.conn.execute("SELECT id FROM v2_review_requests WHERE branch=? AND status='PENDING' ORDER BY created DESC LIMIT 1",(self.branch,)).fetchone()['id']
        self.call(self.teacher,'POST',f"/api/v2/review-requests/{req}",{'decision':'APPROVED'})
        branch=v2_platform._branch(self.conn,self.student,self.branch)
        self.assertEqual(custom['id'],branch['current_stage'])
        rollback=self.call(self.student,'POST',f'/api/v2/projects/{self.project}/requests',{
            'kind':'STAGE_ROLLBACK','branch_id':self.branch,'target_stage':f'{aid}-A','reason':'根据新证据回看起点'})
        outcome=self.call(self.teacher,'POST',f"/api/v2/review-requests/{rollback['id']}",{'decision':'APPROVED'})
        self.assertEqual('APPROVED',outcome['status'])
        self.assertEqual('ARCHIVED',v2_platform._branch(self.conn,self.student,self.branch)['status'])
        branches=v2_platform.context(self.conn,self.student,self.project)['branches']
        new=next(b for b in branches if b['parent']==self.branch)
        self.assertEqual(f'{aid}-A',new['current_stage'])
        self.assertEqual('IN_PROGRESS',next(s['status'] for s in new['stages'] if s['stage']==f'{aid}-A'))

    def test_worksheet_idempotency_template_pin_permissions_and_analysis_scope(self):
        aid=self.conn.execute('SELECT activity FROM projects WHERE id=?',(self.project,)).fetchone()['activity']
        stage=v2_platform.context(self.conn,self.student,self.project)['active_branch']['stages'][0]
        template=self.call(self.teacher,'POST','/api/v2/worksheet-templates',{
            'activity_id':aid,'name':'测量记录','schema':{'fields':[{'id':'value','label':'测量值','type':'number'}]},'stage_ids':[stage['stage']]})
        path=f"/api/v2/branches/{self.branch}/worksheets"
        payload={'stage_instance_id':stage['id'],'template_id':template['id'],'data':{'value':2.5},'request_id':'same-write'}
        first=self.call(self.student,'POST',path,payload)
        retry=self.call(self.student,'POST',path,payload)
        self.assertEqual(first['id'],retry['id'])
        with self.assertRaises(RuntimeError):
            self.call(self.student,'POST',path,{**payload,'data':{'value':3}})
        self.call(self.teacher,'POST','/api/v2/worksheet-templates',{
            'id':template['id'],'version':1,'activity_id':aid,'name':'测量记录新版',
            'schema':{'fields':[{'id':'value','label':'测量值','type':'text'}]},'stage_ids':[stage['stage']]})
        edited=self.call(self.student,'POST',path,{**payload,'request_id':'edit-write','worksheet_id':first['id'],
            'expected_revision':1,'data':{'value':3.5}})
        self.assertEqual(1,edited['template_version'])
        other={'id':'other-teacher','role':'teacher'}
        with self.assertRaises(PermissionError): self.call(other,'GET',f'/api/v2/projects/{self.project}/context')
        self.assertEqual(0,self.conn.execute('SELECT count(*) FROM v2_analyses').fetchone()[0])
        with patch('proposal_app.v2_platform._run_analysis',return_value={
            'observations':[{'text':'记录中包含一项测量值。','evidence_refs':[f"worksheet:{first['id']}@2"]}],
            'possible_interpretations':['可能需要进一步重复测量。'],'missing_evidence':[],'teaching_suggestions':['请补充重复测量的依据。']}):
            report=self.call(self.teacher,'POST','/api/v2/learning-analyses',{
                'project_id':self.project,'branch_id':self.branch,'rubric_id':f'seed-rubric-{aid}'})
        self.assertEqual('COMPLETE',report['status'])
        self.assertEqual([f"worksheet:{first['id']}@2"],report['evidence_refs'])
        self.assertEqual(1,self.conn.execute('SELECT count(*) FROM v2_analyses').fetchone()[0])

    def test_dynamic_skill_seed_and_teacher_edits_survive_migration(self):
        aid=self.conn.execute('SELECT activity FROM projects WHERE id=?',(self.project,)).fetchone()['activity']
        skill=self.conn.execute('SELECT * FROM v2_skills WHERE id=?',(f'seed-{aid}-research-proposal-coach',)).fetchone()
        self.assertIn('按明确的 `tutor_mode`',skill['content'])
        self.assertNotIn('proposal_get_context',skill['content'])
        changed=self.call(self.teacher,'POST','/api/v2/skills',{
            'id':skill['id'],'version':skill['version'],'name':skill['name'],'description':'教师更新','content':'当前教学规则 v2',
            'references':[],'stage_ids':[f'{aid}-A']})
        self.assertEqual(2,changed['version'])
        v2_platform.migrate(self.conn)
        current=self.conn.execute('SELECT content,version FROM v2_skills WHERE id=?',(skill['id'],)).fetchone()
        self.assertEqual([f'{aid}-A'],[row[0] for row in self.conn.execute('SELECT stage FROM v2_skill_stages WHERE skill=?',(skill['id'],))])
        self.assertEqual(('当前教学规则 v2',2),(current['content'],current['version']))

    def test_parse_skill_zip_extracts_skill_and_references(self):
        import base64, io, zipfile
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as zf:
            zf.writestr('__MACOSX/._SKILL.md',b'ignored')
            zf.writestr('custom-coach/SKILL.md','---\nname: custom-coach\ndescription: 自定义辅导技能\n---\n# 指南\n内容正文')
            zf.writestr('custom-coach/references/rubric.md','# 量规参考\n细节')
        parsed=self.call(self.teacher,'POST','/api/v2/skills/parse-zip',{
            'filename':'custom-coach.zip',
            'data_base64':base64.b64encode(buf.getvalue()).decode('ascii'),
        })
        self.assertEqual('custom-coach',parsed['name'])
        self.assertEqual('自定义辅导技能',parsed['description'])
        self.assertEqual([{'name':'rubric.md','content':'# 量规参考\n细节'}],parsed['references'])
        self.assertIsNone(parsed['existing'])
        bad=io.BytesIO()
        with zipfile.ZipFile(bad,'w') as zf: zf.writestr('readme.txt','no skill')
        with self.assertRaises(ValueError):
            self.call(self.teacher,'POST','/api/v2/skills/parse-zip',{
                'filename':'bad.zip','data_base64':base64.b64encode(bad.getvalue()).decode('ascii')})


if __name__=='__main__': unittest.main()
