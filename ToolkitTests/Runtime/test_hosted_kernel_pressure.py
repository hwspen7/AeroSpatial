"""Supervisor evidence is fail-closed and the ordinary checkout launches nothing."""
import json
import os
import subprocess
import sys
import unittest


from aerospatial_tools import cgroup_pressure as module


class HostedKernelPressureTests(unittest.TestCase):
    def test_unapproved_shell_is_refused_before_any_systemd_action(self):
        env=dict(os.environ)
        for key in ('GITHUB_ACTIONS','RUNNER_ENVIRONMENT','RUNNER_OS','GITHUB_RUN_ID','GITHUB_JOB'):
            env.pop(key,None)
        got=subprocess.run([sys.executable,'-m','aerospatial_tools.cgroup_pressure','--hosted-ci'],env=env,capture_output=True,
                           text=True,timeout=10)
        self.assertEqual((got.returncode,got.stdout),(2,''))
        self.assertIn('GitHub-hosted Linux CI',got.stderr)

    def test_supervisor_requires_both_kernel_counters_and_job_terminal_state(self):
        before={'max':0,'oom':0,'oom_kill':0}
        after={'max':10,'oom':1,'oom_kill':2}
        good=json.dumps(dict(event='first-child-under-limit',group='/job.slice/job.service',
                             cap=module.CAP,swap=0,oom_group=1,charged=module.CHILD))
        result=module.verdict('oom-kill',before,after,good,'/job.slice/job.service',True)
        self.assertEqual((result['oom_kill_delta'],result['result']),(2,'verified-kernel-oom'))
        for args in (
            ('signal',before,after,good,'/job.slice/job.service',True),
            ('oom-kill',before,dict(after,oom_kill=0),good,'/job.slice/job.service',True),
            ('oom-kill',before,after,good,'/other.slice/job.service',True),
            ('oom-kill',before,after,good,'/job.slice/job.service',False),
            ('oom-kill',before,after,'{}','/job.slice/job.service',True),
        ):
            with self.subTest(args=args),self.assertRaises(ValueError):
                module.verdict(*args)
