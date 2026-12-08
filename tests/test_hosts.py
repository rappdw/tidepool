import unittest

from tidepool.hosts import (
    GATHER_SSH_OPTIONS, PRINT_STATE_ARGS, Host, local_sandy_path, remote_command,
    sandy_argv,
)


class HostsTest(unittest.TestCase):
    def test_gather_argv_is_exact(self):
        self.assertEqual(
            sandy_argv(Host("host-a"), PRINT_STATE_ARGS, ssh_options=GATHER_SSH_OPTIONS),
            ["ssh", "-n", "-T", "-o", "BatchMode=yes", "host-a",
             "~/.local/bin/sandy --print-state light"])

    def test_custom_absolute_path_is_quoted(self):
        self.assertEqual(remote_command("/opt/my sandy/sandy", PRINT_STATE_ARGS),
                         "'/opt/my sandy/sandy' --print-state light")

    def test_tilde_path_keeps_tilde_unquoted(self):
        self.assertEqual(remote_command("~/my dir/sandy", PRINT_STATE_ARGS),
                         "~/'my dir/sandy' --print-state light")

    def test_args_are_quoted(self):
        self.assertEqual(
            remote_command("~/.local/bin/sandy", ["--workspace", "/w/a b"]),
            "~/.local/bin/sandy --workspace '/w/a b'")

    def test_local_argv_has_no_ssh(self):
        self.assertEqual(
            sandy_argv(Host("mac", local=True), PRINT_STATE_ARGS,
                       ssh_options=GATHER_SSH_OPTIONS, env={"HOME": "/x/h"}),
            ["/x/h/.local/bin/sandy", "--print-state", "light"])

    def test_local_absolute_path_unchanged(self):
        self.assertEqual(local_sandy_path("/opt/s/sandy", {"HOME": "/x/h"}),
                         "/opt/s/sandy")

    def test_step_04_attach_shape(self):
        self.assertEqual(
            sandy_argv(Host("h"), ["--attach", "--workspace", "/w/a b"],
                       ssh_options=("-t",)),
            ["ssh", "-t", "h", "~/.local/bin/sandy --attach --workspace '/w/a b'"])


if __name__ == "__main__":
    unittest.main()
