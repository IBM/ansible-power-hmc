from __future__ import absolute_import, division, print_function
__metaclass__ = type

import pytest
import importlib

IMPORT_HMC_CLI_CLIENT = "ansible_collections.ibm.power_hmc.plugins.module_utils.hmc_cli_client"

from ansible_collections.ibm.power_hmc.plugins.module_utils.hmc_exceptions import HmcError
from ansible_collections.ibm.power_hmc.plugins.module_utils.hmc_exceptions import ParameterError

PAYLOADS = [
    "x'; touch /tmp/poc; echo '",
    "$(touch /tmp/poc)",
    "`touch /tmp/poc`",
    "a && touch /tmp/poc",
    "a | touch /tmp/poc",
    "a\ntouch /tmp/poc",
    "-oProxyCommand=touch /tmp/poc",
    'a "b" \'c\' $HOME ~',
]

valid_hosts = [
    "1.2.3.4",
    "hmc1",
    "hmc-terra-03.phmc.tadn.ibm.com",
    "hmc_1.example.com",
    "fe80::1",
    "2001:db8::1",
    "  1.2.3.4  ",
]

invalid_hosts = [
    "127.0.0.1; whoami; id; touch /tmp/ibm_vulnerable",
    "1.2.3.4 && id",
    "1.2.3.4|id",
    "$(id)",
    "`id`",
    "1.2.3.4\nid",
    "a b",
    "",
    "-oProxyCommand=x",
    "1.2.3.4:22",
    "host'name",
]


@pytest.fixture
def cli(mocker, monkeypatch):
    monkeypatch.delenv('ANSIBLE_HOST_KEY_CHECKING', raising=False)
    monkeypatch.delenv('ANSIBLE_PRIVATE_KEY_FILE', raising=False)
    module = mocker.MagicMock()
    module.run_command.return_value = (0, "ok", "")
    return importlib.import_module(IMPORT_HMC_CLI_CLIENT), module


def run_args(module):
    """Positional arguments (the command) and keyword arguments of the single run_command call."""
    assert module.run_command.call_count == 1
    args, kwargs = module.run_command.call_args
    return args[0], kwargs


@pytest.mark.parametrize("host", valid_hosts)
def test_valid_hmc_host_is_accepted(cli, host):
    hmc_cli_client, module = cli
    conn = hmc_cli_client.HmcCliConnection(module, host, "hscroot", "pw")
    assert conn.ip == host.strip()


@pytest.mark.parametrize("host", invalid_hosts)
def test_invalid_hmc_host_is_rejected(cli, host):
    hmc_cli_client, module = cli
    with pytest.raises(ParameterError) as e:
        hmc_cli_client.HmcCliConnection(module, host, "hscroot", "pw")
    assert "Invalid hmc_host value" in repr(e.value)
    module.run_command.assert_not_called()


def test_missing_hmc_host_raises_the_expected_parameter_error(cli):
    hmc_cli_client, module = cli
    with pytest.raises(ParameterError) as e:
        hmc_cli_client.HmcCliConnection(module, None, "hscroot", "pw")
    assert repr(e.value) == "ParameterError: mandatory parameter 'hmc_host' is missing"


def test_execute_with_password(cli):
    hmc_cli_client, module = cli
    conn = hmc_cli_client.HmcCliConnection(module, "1.2.3.4", "hscroot", "pw")
    assert conn.execute("lshmc -V") == "ok"
    cmd, kwargs = run_args(module)
    assert cmd == ['sshpass', '-p', 'pw', 'ssh', '--', 'hscroot@1.2.3.4', 'lshmc -V']
    assert not kwargs.get('use_unsafe_shell', False)
    assert kwargs['expand_user_and_vars'] is False


def test_execute_without_password_uses_plain_ssh(cli):
    hmc_cli_client, module = cli
    hmc_cli_client.HmcCliConnection(module, "1.2.3.4", "hscroot", None).execute("lshmc -V")
    cmd, kwargs = run_args(module)
    assert cmd == ['ssh', '--', 'hscroot@1.2.3.4', 'lshmc -V']
    assert not kwargs.get('use_unsafe_shell', False)


def test_execute_with_private_key_file(cli, monkeypatch):
    hmc_cli_client, module = cli
    monkeypatch.setenv('ANSIBLE_PRIVATE_KEY_FILE', '/home/u/.ssh/key')
    hmc_cli_client.HmcCliConnection(module, "1.2.3.4", "hscroot", None).execute("lshmc -V")
    cmd, _ = run_args(module)
    assert cmd == ['ssh', '-i', '/home/u/.ssh/key', '--', 'hscroot@1.2.3.4', 'lshmc -V']


def test_password_takes_precedence_over_private_key_file(cli, monkeypatch):
    hmc_cli_client, module = cli
    monkeypatch.setenv('ANSIBLE_PRIVATE_KEY_FILE', '/home/u/.ssh/key')
    hmc_cli_client.HmcCliConnection(module, "1.2.3.4", "hscroot", "pw").execute("lshmc -V")
    cmd, _ = run_args(module)
    assert cmd[:4] == ['sshpass', '-p', 'pw', 'ssh']
    assert '-i' not in cmd


@pytest.mark.parametrize("value", ['False', 'false', 'FALSE', '0', 'no', 'No', 'NO'])
def test_host_key_checking_disabled(cli, monkeypatch, value):
    hmc_cli_client, module = cli
    monkeypatch.setenv('ANSIBLE_HOST_KEY_CHECKING', value)
    hmc_cli_client.HmcCliConnection(module, "1.2.3.4", "hscroot", "pw").execute("lshmc -V")
    cmd, _ = run_args(module)
    assert cmd == ['sshpass', '-p', 'pw', 'ssh', '-o', 'StrictHostKeyChecking=no', '--', 'hscroot@1.2.3.4', 'lshmc -V']


def test_host_key_checking_left_on_by_default(cli):
    hmc_cli_client, module = cli
    hmc_cli_client.HmcCliConnection(module, "1.2.3.4", "hscroot", "pw").execute("lshmc -V")
    cmd, _ = run_args(module)
    assert 'StrictHostKeyChecking=no' not in cmd


@pytest.mark.parametrize("payload", PAYLOADS)
def test_password_payload_is_a_single_literal_argument(cli, payload):
    hmc_cli_client, module = cli
    hmc_cli_client.HmcCliConnection(module, "1.2.3.4", "hscroot", payload).execute("lshmc -V")
    cmd, kwargs = run_args(module)
    assert isinstance(cmd, list)
    assert cmd == ['sshpass', '-p', payload, 'ssh', '--', 'hscroot@1.2.3.4', 'lshmc -V']
    assert not kwargs.get('use_unsafe_shell', False)
    assert kwargs['expand_user_and_vars'] is False


@pytest.mark.parametrize("payload", PAYLOADS)
def test_username_payload_is_one_argument_after_double_dash(cli, payload):
    hmc_cli_client, module = cli
    hmc_cli_client.HmcCliConnection(module, "1.2.3.4", payload, "pw").execute("lshmc -V")
    cmd, kwargs = run_args(module)
    assert isinstance(cmd, list)
    assert cmd[cmd.index('--') + 1] == payload + '@1.2.3.4'
    # the user can never be placed where ssh would parse it as an option
    assert cmd.index('--') < cmd.index(payload + '@1.2.3.4')
    assert not kwargs.get('use_unsafe_shell', False)


@pytest.mark.parametrize("payload", PAYLOADS)
def test_hmc_command_payload_is_passed_to_the_hmc_unmodified_as_one_argument(cli, payload):
    hmc_cli_client, module = cli
    hmc_cli_client.HmcCliConnection(module, "1.2.3.4", "hscroot", "pw").execute(payload)
    cmd, kwargs = run_args(module)
    assert cmd[-1] == payload
    assert cmd[-2] == 'hscroot@1.2.3.4'
    assert not kwargs.get('use_unsafe_shell', False)


def test_hmc_command_with_pipe_and_quotes_is_unmodified(cli):
    hmc_cli_client, module = cli
    cmd_in = 'lshmcusr -F name | grep -Ev "(root|hscpe)$"'
    hmc_cli_client.HmcCliConnection(module, "1.2.3.4", "hscroot", "pw").execute(cmd_in)
    cmd, _ = run_args(module)
    assert cmd[-1] == cmd_in


def test_failure_raises_hmc_error_with_output(cli):
    hmc_cli_client, module = cli
    module.run_command.return_value = (1, "out text", "some error")
    with pytest.raises(HmcError) as e:
        hmc_cli_client.HmcCliConnection(module, "1.2.3.4", "hscroot", "pw").execute("lshmc -V")
    assert "some error" in repr(e.value)


def test_failure_without_output_reports_sshpass_return_code(cli):
    hmc_cli_client, module = cli
    module.run_command.return_value = (5, "", "")
    with pytest.raises(HmcError) as e:
        hmc_cli_client.HmcCliConnection(module, "1.2.3.4", "hscroot", "pw").execute("lshmc -V")
    assert "Invalid/incorrect password" in repr(e.value)
