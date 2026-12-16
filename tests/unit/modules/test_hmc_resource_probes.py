from __future__ import absolute_import, division, print_function
__metaclass__ = type

import pytest
import importlib

IMPORT_HMC_RESOURCE = "ansible_collections.ibm.power_hmc.plugins.module_utils.hmc_resource"

PAYLOADS = [
    "127.0.0.1; whoami; id; touch /tmp/ibm_vulnerable",
    "1.2.3.4 && id",
    "$(id)",
    "`id`",
    "-oProxyCommand=touch /tmp/poc",
]


def make_hmc(mocker, stdout):
    hmc_resource = importlib.import_module(IMPORT_HMC_RESOURCE)
    hmcconn = mocker.MagicMock()
    hmcconn.module.run_command.return_value = (0, stdout, "")
    return hmc_resource.Hmc(hmcconn), hmcconn.module


def test_ping_test_uses_argument_list_and_no_shell(mocker):
    hmc, module = make_hmc(mocker, "2 packets received")
    assert hmc.pingTest(" 1.2.3.4 ") == "Alive"
    args, kwargs = module.run_command.call_args
    assert args[0] == ["ping", "-c", "2", "--", "1.2.3.4"]
    assert not kwargs.get('use_unsafe_shell', False)


@pytest.mark.parametrize("stdout, expected", [("0 packets received", "No response"),
                                              ("1 packets received", "Partial Response"),
                                              ("2 packets received", "Alive"),
                                              ("2 received", "Alive"),
                                              ("", "No response")])
def test_ping_test_result_mapping(mocker, stdout, expected):
    hmc = make_hmc(mocker, stdout)[0]
    assert hmc.pingTest("1.2.3.4") == expected


@pytest.mark.parametrize("payload", PAYLOADS)
def test_ping_test_payload_stays_one_argument(mocker, payload):
    hmc, module = make_hmc(mocker, "")
    hmc.pingTest(payload)
    args, kwargs = module.run_command.call_args
    assert isinstance(args[0], list)
    assert args[0][:3] == ["ping", "-c", "2"]
    assert args[0][3] == "--"
    assert args[0][4] == payload.strip()
    assert len(args[0]) == 5
    assert not kwargs.get('use_unsafe_shell', False)


def test_ssh_test_uses_argument_list_and_no_shell(mocker):
    hmc, module = make_hmc(mocker, "Alive")
    assert hmc.sshTest(" 1.2.3.4 ", " hscroot ") == "Alive"
    args, kwargs = module.run_command.call_args
    assert args[0] == ["ssh", "-o", "ConnectTimeout=5", "-o", "Batchmode=yes", "--", "hscroot@1.2.3.4", "echo", "Alive"]
    assert not kwargs.get('use_unsafe_shell', False)


def test_ssh_test_no_response(mocker):
    hmc = make_hmc(mocker, "")[0]
    assert hmc.sshTest("1.2.3.4", "hscroot") == "No response"


@pytest.mark.parametrize("payload", PAYLOADS)
def test_ssh_test_payloads_stay_inside_one_argument(mocker, payload):
    hmc, module = make_hmc(mocker, "")
    hmc.sshTest(payload, "hscroot")
    hmc.sshTest("1.2.3.4", payload)
    for call in module.run_command.call_args_list:
        args, kwargs = call
        assert isinstance(args[0], list)
        assert len(args[0]) == 9
        assert args[0][5] == "--"
        assert not kwargs.get('use_unsafe_shell', False)
