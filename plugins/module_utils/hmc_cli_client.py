from __future__ import absolute_import, division, print_function
__metaclass__ = type
import logging
import os
import re
from collections import OrderedDict
from ansible_collections.ibm.power_hmc.plugins.module_utils.hmc_exceptions import HmcError
from ansible_collections.ibm.power_hmc.plugins.module_utils.hmc_exceptions import ParameterError
logger = logging.getLogger(__name__)

# Whitelist: valid IPv4, IPv6, and hostname/FQDN characters only
_SAFE_HOST = re.compile(
    r'^('
    r'(\d{1,3}\.){3}\d{1,3}'                               # IPv4
    r'|'
    r'[0-9a-fA-F:]{2,39}'                                  # IPv6
    r'|'
    r'[a-zA-Z0-9]([a-zA-Z0-9_\-\.]{0,251}[a-zA-Z0-9])?'  # hostname / FQDN (underscore allowed)
    r')$'
)


def resolve_return_code(rc):
    if rc == 1:
        return "Invalid command line argument"
    elif rc == 2:
        return "Conflicting arguments given"
    elif rc == 3:
        return "General runtime error"
    elif rc == 4:
        return "Unrecognized response from ssh (parse error)"
    elif rc == 5:
        return "Invalid/incorrect password"
    elif rc == 6:
        return "Host public key is unknown. sshpass exits without confirming the new key."
    else:
        return "Unknown issue"


class HmcCliConnection:

    ##
    # Constructor for HmcCliConnection
    #
    def __init__(self, module, ip, username, password):
        if ip is None:
            raise ParameterError("mandatory parameter 'hmc_host' is missing")
        ip = ip.strip()
        if not _SAFE_HOST.match(ip):
            raise ParameterError("Invalid hmc_host value: '%s'. "
                                 "Must be a valid IPv4, IPv6, or hostname." % ip)
        self.ip = ip
        self.pwd = password
        self.user = username
        self.module = module

    def execute(self, cmd):
        stderr = None
        stdout = None

        ssh_opts = []
        ssh_private_key_file = None
        # This env 'ANSIBLE_HOST_KEY_CHECKING' only will work in case if it is set as environment variable
        # All other options like from ansible config file or inventory file wont work
        if os.environ.get('ANSIBLE_HOST_KEY_CHECKING') in ['False', 'false', 'FALSE', '0', 'no', 'No', 'NO']:
            ssh_opts = ['-o', 'StrictHostKeyChecking=no']

        # This env 'ANSIBLE_PRIVTAE_KEY_FILE' takes the input of ssh private key file with absolute path
        if os.environ.get('ANSIBLE_PRIVATE_KEY_FILE'):
            ssh_private_key_file = os.environ.get('ANSIBLE_PRIVATE_KEY_FILE')

        logger.debug("COMMAND: %s", cmd)

        # The command is built as an argument list and no local shell is involved, so user supplied values
        # (user, password, key file, cmd) are always exactly one argument. '--' ends ssh option parsing so a
        # user such as '-oProxyCommand=...' cannot be taken as an option. 'cmd' is delivered as a single
        # argument, exactly as the former single-quoted form did, for the HMC shell to interpret.
        destination = '{0}@{1}'.format(self.user, self.ip)
        if self.pwd:
            ssh_hmc_cmd = ['sshpass', '-p', self.pwd, 'ssh'] + ssh_opts + ['--', destination, cmd]
        elif ssh_private_key_file:
            ssh_hmc_cmd = ['ssh', '-i', ssh_private_key_file] + ssh_opts + ['--', destination, cmd]
        else:
            ssh_hmc_cmd = ['ssh'] + ssh_opts + ['--', destination, cmd]

        # expand_user_and_vars=False keeps '$' and '~' in passwords/commands literal (no shell, no expansion)
        status_code, stdout, stderr = self.module.run_command(ssh_hmc_cmd, expand_user_and_vars=False)

        if status_code != 0:
            stderr = stderr.replace("\n", "").replace("\r", "").replace("\\", "")
            stdout = stdout.replace("\r", "").replace("..|", "\n").replace("../", "\n").replace("..-", "\n").replace("\\", "\n").replace("...", "")
            stdout = "".join(list(OrderedDict.fromkeys(stdout.split("\n"))))
            errMsg = None
            if stdout not in (None, '') and stderr:
                errMsg = stdout + " ERROR MSG => " + stderr
            elif stdout not in (None, ''):
                errMsg = stdout
            else:
                errMsg = stderr
            if not errMsg:
                raise HmcError(resolve_return_code(status_code))
            else:
                raise HmcError(errMsg)

        logger.debug("COMMAND RESULT: %s", stdout)
        return stdout
