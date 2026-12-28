import pytest

from pruefschwarm.guard import Blocked, Guard, check_local_url


@pytest.fixture
def guard(tmp_path):
    (tmp_path / "shop").mkdir()
    (tmp_path / "shop-private").mkdir()
    (tmp_path / "shop-private" / "secret.txt").write_text("x")
    return Guard(tmp_path / "shop")


def test_path_inside_is_allowed(guard):
    assert guard.path("a/b.py") == guard.root / "a" / "b.py"


@pytest.mark.parametrize("target", ["../shop-private/secret.txt", "/etc/passwd", "a/../../x", "bad\0name"])
def test_path_outside_is_blocked(guard, target):
    with pytest.raises(Blocked):
        guard.path(target)


def test_neighbour_folder_with_same_prefix_is_blocked(guard):
    with pytest.raises(Blocked):
        guard.path(guard.root.parent / "shop-private" / "secret.txt")


def test_symlink_to_the_outside_is_blocked(guard):
    (guard.root / "link").symlink_to(guard.root.parent / "shop-private")
    with pytest.raises(Blocked):
        guard.path("link/secret.txt")


@pytest.mark.parametrize("url", ["http://localhost:80/", "http://127.0.0.1/", "http://192.168.1.5/", "http://[::1]/"])
def test_local_urls_are_allowed(url):
    assert check_local_url(url) == url


@pytest.mark.parametrize("url", [
    "http://10.example.com/", "http://127.example.com/", "https://example.com/", "http://8.8.8.8/",
    "http://169.254.169.254/latest/", "http://[::ffff:169.254.169.254]/", "http://[::ffff:8.8.8.8]/",
    "http://[fd00:ec2::254]/", "http://[::1%25x]/", "http://[::1%2eexample.com]/", "http://127.0.0.1%2eexample.com/",
    "http://127.0.0.1\\@example.com/", "http://127.0.0.1\n.example.com/", "http://0.0.0.0/", "http://localhost@example.com/", "file:///etc/passwd", "",
])
def test_other_urls_are_blocked(url):
    with pytest.raises(Blocked):
        check_local_url(url)
