from __future__ import absolute_import, division, print_function
__metaclass__ = type

import pytest
import importlib

IMPORT_HMC_UPDATE_UPGRADE = "ansible_collections.ibm.power_hmc.plugins.modules.hmc_update_upgrade"

PAYLOADS = [
    "x'; touch /tmp/poc; echo '",
    "$(touch /tmp/poc)",
    "`touch /tmp/poc`",
    "a && touch /tmp/poc",
    "a | touch /tmp/poc",
    "-oProxyCommand=touch /tmp/poc",
    "pw ssh -oProxyCommand=x",
]


def make_params(user="hscroot", password="pw", host="1.2.3.4", build_file="/img/path"):
    return {'hmc_host': host,
            'hmc_auth': {'username': user, 'password': password},
            'build_config': {'build_file': build_file}}


@pytest.fixture
def upd(mocker):
    module = importlib.import_module(IMPORT_HMC_UPDATE_UPGRADE)
    ansible_module = mocker.MagicMock()
    ansible_module.run_command.return_value = (0, "out", "")
    return module, ansible_module


def only_call(ansible_module):
    assert ansible_module.run_command.call_count == 1
    args, kwargs = ansible_module.run_command.call_args
    return args[0], kwargs


def test_hmc_ssh_cmd_layout(upd):
    module = upd[0]
    assert module.hmc_ssh_cmd(make_params(), "ls x") == ['sshpass', '-p', 'pw', 'ssh', '--', 'hscroot@1.2.3.4', 'ls x']


def test_run_hmc_ssh_uses_argument_list_without_shell_or_expansion(upd):
    module, ansible_module = upd
    assert module.run_hmc_ssh(ansible_module, make_params(), "ls x") == (0, "out", "")
    cmd, kwargs = only_call(ansible_module)
    assert isinstance(cmd, list)
    assert not kwargs.get('use_unsafe_shell', False)
    assert kwargs['expand_user_and_vars'] is False


@pytest.mark.parametrize("payload", PAYLOADS)
def test_user_and_password_payloads_are_single_arguments(upd, payload):
    module, ansible_module = upd
    module.run_hmc_ssh(ansible_module, make_params(user=payload), "ls x")
    cmd = only_call(ansible_module)[0]
    assert cmd == ['sshpass', '-p', 'pw', 'ssh', '--', payload + '@1.2.3.4', 'ls x']

    ansible_module.run_command.reset_mock()
    module.run_hmc_ssh(ansible_module, make_params(password=payload), "ls x")
    cmd = only_call(ansible_module)[0]
    assert cmd == ['sshpass', '-p', payload, 'ssh', '--', 'hscroot@1.2.3.4', 'ls x']


def test_password_is_not_logged(upd, mocker):
    module, ansible_module = upd
    logged = mocker.patch.object(module.logger, 'debug')
    module.run_hmc_ssh(ansible_module, make_params(password="SECRET_PW_VALUE"), "ls x")
    assert all("SECRET_PW_VALUE" not in str(c) for c in logged.call_args_list)


def test_remove_image_lists_then_removes(upd):
    module, ansible_module = upd
    module.remove_image_from_hmc(ansible_module, make_params())
    cmds = [c[0][0][-1] for c in ansible_module.run_command.call_args_list]
    assert cmds == ['ls network_install', 'rm -rf network_install']


def test_remove_image_does_not_remove_when_directory_is_absent(upd):
    module, ansible_module = upd
    ansible_module.run_command.return_value = (2, "", "No such file")
    module.remove_image_from_hmc(ansible_module, make_params())
    cmds = [c[0][0][-1] for c in ansible_module.run_command.call_args_list]
    assert cmds == ['ls network_install']


@pytest.mark.parametrize("rc, expected", [(0, True), (2, False), (255, False)])
def test_check_image_in_hmc_result(upd, rc, expected):
    module, ansible_module = upd
    ansible_module.run_command.return_value = (rc, "", "")
    assert module.check_image_in_hmc(ansible_module, make_params()) is expected


@pytest.mark.parametrize("build_file, remote", [
    ("/img/path", "ls /img/path"),
    ("/my images/x.iso", "ls '/my images/x.iso'"),
])
def test_check_image_in_hmc_quotes_the_path_for_the_hmc_shell(upd, build_file, remote):
    module, ansible_module = upd
    module.check_image_in_hmc(ansible_module, make_params(build_file=build_file))
    cmd = only_call(ansible_module)[0]
    assert cmd[-1] == remote


@pytest.mark.parametrize("payload", ["/x; touch /tmp/poc", "/x$(touch /tmp/poc)", "/x`id`", "/x' ; touch /tmp/poc ; echo '", "/x | id"])
def test_build_file_payload_is_one_quoted_word_for_the_hmc(upd, payload):
    import shlex
    module, ansible_module = upd
    module.check_image_in_hmc(ansible_module, make_params(build_file=payload))
    cmd = only_call(ansible_module)[0]
    assert len(cmd) == 7
    # What the HMC shell sees: the command 'ls' plus exactly the original path as its only argument
    assert shlex.split(cmd[-1]) == ['ls', payload]
