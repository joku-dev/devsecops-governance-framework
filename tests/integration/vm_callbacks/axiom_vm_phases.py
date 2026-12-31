"""Controller-only callback for the disposable VM test, never a deployment plugin."""
import os
import time

from ansible.plugins.callback import CallbackBase


# Never emit task names, arguments, results, command text, inventories or host data.
PHASES = {
    'Install host prerequisites from Ubuntu repositories': 'prerequisites',
    'Checkout the target in a disposable candidate directory': 'checkout',
    'Prepare the hash-locked runtime and verify OPA': 'toolchain',
    'Validate the prepared candidate using its exact toolchain': 'validation',
    'Reject unsupported migration or downgrade before stopping any service': 'schema_guard',
    'Create the private VM backup': 'backup',
    'Verify all copied backup contents on the controller': 'backup_verify',
    'Checkout the exact prepared revision without cleaning private state': 'activate_checkout',
    'Import using the installed schema and exact original bytes': 'import',
    'Start and enable the installed service': 'activate_start',
    'Verify anonymous boundary, real login, data access and logout': 'activate_smoke',
    'Record the successful active version': 'receipt',
    'Stop the unsuccessful activation': 'recovery_stop',
    'Disable an unsuccessful first installation until explicitly retried': 'recovery_disable',
    'Restore the previous exact checkout': 'recovery_checkout',
    'Restart the previous service when it was running': 'recovery_restart',
    'Verify recovered service': 'recovery_smoke',
    'Report unsuccessful activation without declaring success': 'recovery_refusal',
    'Verify an unchanged installation without restarting it': 'unchanged_smoke',
    'Release the VM deployment lock': 'unlock',
}


class CallbackModule(CallbackBase):
    CALLBACK_VERSION = 2.0
    CALLBACK_TYPE = 'aggregate'
    CALLBACK_NAME = 'axiom_vm_phases'
    CALLBACK_NEEDS_ENABLED = True

    def __init__(self):
        super().__init__()
        self.fd = int(os.environ['AXIOM_VM_PHASE_FD'])
        os.set_inheritable(self.fd, False)

    def event(self, task, status):
        phase = PHASES.get(task.name)
        if phase is not None:
            os.write(self.fd, f'{phase} {status} {time.monotonic_ns()}'.encode('ascii'))

    def v2_runner_on_start(self, host, task):
        self.event(task, 'start')

    def v2_runner_on_ok(self, result):
        self.event(result.task, 'ok')

    def v2_runner_on_skipped(self, result):
        self.event(result.task, 'skipped')

    def v2_runner_on_failed(self, result, ignore_errors=False):
        self.event(result.task, 'failed')

    def v2_runner_on_unreachable(self, result):
        self.event(result.task, 'unreachable')
