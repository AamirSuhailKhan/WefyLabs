"""Real environment/dotenv settings sources, rather than constructor-only config."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/launch'))
from safe_runtime import clean_environment

CHILD=r'''
import json,logging,sys,tempfile
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from safe_runtime import install_guard
install_guard()
from app.common.config.validated_settings import EnterpriseSettings,load_settings
values=json.loads(sys.argv[2]);mode=sys.argv[3]
if mode=='loader':
    load_settings()
else:
    try:
        if mode=='dotenv':
            with tempfile.TemporaryDirectory(prefix='wefylabs-v6-settings-') as folder:
                path=Path(folder)/'synthetic.env'
                path.write_text(''.join(key+"='"+value+"'\n" for key,value in values.items()),encoding='utf-8')
                settings=EnterpriseSettings(_env_file=path)
            cleaned=not Path(folder).exists()
        else:
            settings=EnterpriseSettings(_env_file=None,**(values if mode=='kwargs' else {}))
            cleaned=True
    except Exception as error:
        print(json.dumps({'accepted':False,'error_type':type(error).__name__}))
    else:
        print(json.dumps({'accepted':True,'cors':settings.CORS_ORIGINS,
                          'admins':settings.SUPER_ADMIN_EMAILS,'temp_removed':cleaned}))
'''


class SettingsListEnvironmentTests(unittest.TestCase):
    def probe(self,values,mode='environment'):
        env=clean_environment()
        for name in ['CORS_ORIGINS','SUPER_ADMIN_EMAILS']:env.pop(name,None)
        if mode in {'environment','loader'}:env.update(values)
        process=subprocess.run([sys.executable,'-c',CHILD,str(ROOT/'scripts/launch'),json.dumps(values),mode],
            cwd=ROOT/'apps/api',env=env,capture_output=True,text=True,encoding='utf-8',timeout=20)
        if mode=='loader':return process
        self.assertEqual(process.returncode,0,process.stderr[-1500:])
        return json.loads(process.stdout)

    def test_cors_csv_from_actual_environment(self):
        result=self.probe({'CORS_ORIGINS':'https://one.example.invalid, https://two.example.invalid'})
        self.assertTrue(result['accepted'],result)
        self.assertEqual(result['cors'],['https://one.example.invalid','https://two.example.invalid'])

    def test_admin_csv_from_actual_environment(self):
        result=self.probe({'SUPER_ADMIN_EMAILS':'owner@example.invalid, reviewer@example.invalid'})
        self.assertTrue(result['accepted'],result)
        self.assertEqual(result['admins'],['owner@example.invalid','reviewer@example.invalid'])

    def test_json_arrays_from_actual_environment(self):
        result=self.probe({'CORS_ORIGINS':' ["https://one.example.invalid", "https://two.example.invalid"] ',
                           'SUPER_ADMIN_EMAILS':' ["owner@example.invalid"] '})
        self.assertTrue(result['accepted'],result)
        self.assertEqual(result['cors'],['https://one.example.invalid','https://two.example.invalid'])
        self.assertEqual(result['admins'],['owner@example.invalid'])

    def test_empty_values_and_blank_csv_items_do_not_create_authorities(self):
        for value in ['', '   ', ' , , ', '[]']:
            with self.subTest(value=value):
                result=self.probe({'CORS_ORIGINS':value,'SUPER_ADMIN_EMAILS':value})
                self.assertTrue(result['accepted'],result)
                self.assertEqual(result['cors'],[])
                self.assertEqual(result['admins'],[])

    def test_python_list_constructor_remains_supported(self):
        result=self.probe({'CORS_ORIGINS':['https://one.example.invalid'],'SUPER_ADMIN_EMAILS':['owner@example.invalid']},'kwargs')
        self.assertTrue(result['accepted'],result)
        self.assertEqual(result['cors'],['https://one.example.invalid'])
        self.assertEqual(result['admins'],['owner@example.invalid'])

    def test_csv_and_json_dotenv_sources(self):
        for value in ['https://one.example.invalid,https://two.example.invalid',
                      '["https://one.example.invalid", "https://two.example.invalid"]']:
            with self.subTest(value=value):
                result=self.probe({'CORS_ORIGINS':value,'SUPER_ADMIN_EMAILS':'owner@example.invalid'},'dotenv')
                self.assertTrue(result['accepted'],result)
                self.assertEqual(result['cors'],['https://one.example.invalid','https://two.example.invalid'])
                self.assertEqual(result['admins'],['owner@example.invalid'])
                self.assertTrue(result['temp_removed'])

    def test_malformed_json_and_non_string_arrays_reject(self):
        for value in ['["unterminated"', '{"origin":"https://one.example.invalid"}', '[1]', '[null]']:
            for field in ['CORS_ORIGINS','SUPER_ADMIN_EMAILS']:
                with self.subTest(value=value,field=field):
                    self.assertFalse(self.probe({field:value})['accepted'])

    def test_loader_diagnostic_does_not_echo_invalid_environment_value(self):
        marker='synthetic-environment-list-value-do-not-echo'
        process=self.probe({'CORS_ORIGINS':'["'+marker+'"'},'loader')
        self.assertNotEqual(process.returncode,0)
        self.assertNotIn(marker,process.stdout+process.stderr)
        self.assertIn('Application configuration validation failed',process.stderr)

    def test_missing_fields_retain_defaults_without_admin_authority(self):
        result=self.probe({})
        self.assertTrue(result['accepted'],result)
        self.assertTrue(result['cors'])
        self.assertEqual(result['admins'],[])


if __name__=='__main__':unittest.main()
