from __future__ import absolute_import, division, print_function
__metaclass__ = type

import pytest
import importlib

IMPORT_HMC_COMMAND = "ansible_collections.ibm.power_hmc.plugins.modules.hmc_command"

hmc_auth = {'username': 'hscroot', 'password': 'password_value'}

commands = [
    "lshmc -V",
    'lshmcusr -F name | grep -Ev "(root|hscpe)$"',
    "lssyscfg -r sys -F name,state",
    "someVerbNotKnownToTheCollection --option",
]


def common_mock_setup(mocker):
    hmc_command = importlib.import_module(IMPORT_HMC_COMMAND)
    conn = mocker.patch.object(hmc_command, 'HmcCliConnection').return_value
    conn.execute.return_value = "line1\nline2\n"
    return hmc_command, conn


@pytest.mark.parametrize("cmd", commands)
def test_cmd_is_passed_to_execute_unmodified(mocker, cmd):
    hmc_command, conn = common_mock_setup(mocker)
    module = mocker.MagicMock()
    params = {'hmc_host': '1.2.3.4', 'hmc_auth': hmc_auth, 'cmd': cmd}
    changed, output = hmc_command.run_hmc_adhoc_command(module, params)[:2]
    conn.execute.assert_called_once_with(cmd)
    assert changed is True
    assert output == ["line1", "line2"]
    module.fail_json.assert_not_called()


def test_hmc_error_fails_the_module(mocker):
    hmc_command, conn = common_mock_setup(mocker)
    hmc_exceptions = importlib.import_module("ansible_collections.ibm.power_hmc.plugins.module_utils.hmc_exceptions")
    conn.execute.side_effect = hmc_exceptions.HmcError("boom")
    module = mocker.MagicMock()
    module.fail_json.side_effect = SystemExit
    params = {'hmc_host': '1.2.3.4', 'hmc_auth': hmc_auth, 'cmd': 'lshmc -V'}
    with pytest.raises(SystemExit):
        hmc_command.run_hmc_adhoc_command(module, params)
    assert "boom" in module.fail_json.call_args.kwargs['msg']


@pytest.mark.parametrize("host", ["127.0.0.1; id", "$(id)", "-oProxyCommand=x", ""])
def test_invalid_hmc_host_fails_the_module_cleanly(mocker, host):
    hmc_command = importlib.import_module(IMPORT_HMC_COMMAND)
    module = mocker.MagicMock()
    module.fail_json.side_effect = SystemExit
    params = {'hmc_host': host, 'hmc_auth': hmc_auth, 'cmd': 'lshmc -V'}
    with pytest.raises(SystemExit):
        hmc_command.run_hmc_adhoc_command(module, params)
    assert "Invalid hmc_host value" in module.fail_json.call_args.kwargs['msg']
    module.run_command.assert_not_called()
