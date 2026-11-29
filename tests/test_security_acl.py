import unittest

from filesystem.core import FileSystemError
from filesystem.security import SecureFileSystem


class AccessControlListTests(unittest.TestCase):
    def test_named_user_acl_grants_read_but_denies_write(self):
        fs = SecureFileSystem(password="rootpass")
        fs.login("root", "rootpass")
        fs.useradd("ana", "admin", (), "anapass")
        fs.create_text("/confidencial.txt", "segredo")
        fs.chmod("/confidencial.txt", 0o600)
        fs.set_acl("/confidencial.txt", users=["ana:r--"], mask="r--")
        self.assertIn("user:ana:r--", fs.get_acl("/confidencial.txt"))

        fs.login("ana", "anapass")
        fs.check_access(fs.file("/confidencial.txt"), 4)
        with self.assertRaisesRegex(FileSystemError, "NEGADO"):
            fs.check_access(fs.file("/confidencial.txt"), 2)

    def test_named_group_acl_grants_access_to_member(self):
        fs = SecureFileSystem(password="rootpass")
        fs.login("root", "rootpass")
        fs.groupadd("devs")
        fs.useradd("bia", "admin", ["devs"], "biapass")
        fs.create_text("/codigo", "código")
        fs.chmod("/codigo", 0o600)
        fs.set_acl("/codigo", groups=["devs:r--"], mask="r--")
        fs.login("bia", "biapass")
        fs.check_access(fs.file("/codigo"), 4)


if __name__ == "__main__":
    unittest.main()
