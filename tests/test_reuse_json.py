"""--reuse-json must process every saved post, not just the first batch."""

import json
import sys

import pytest

from tumblr_backup import main as tb_main

TOTAL_POSTS = 2 * tb_main.MAX_POSTS + 21
BASE_TIMESTAMP = 1_600_000_000  # 2020-09-13 12:26:40 UTC


def make_post(n: int) -> dict:
    return {
        'id': n, 'blog_name': 'example', 'type': 'text',
        'timestamp': BASE_TIMESTAMP + n, 'liked_timestamp': BASE_TIMESTAMP + n, 'date': '2020-09-13 12:26:40 GMT',
        'post_url': f'https://example.tumblr.com/post/{n}', 'short_url': f'https://tmblr.co/{n}',
        'tags': [], 'title': f'Post {n}', 'body': '<p>hi</p>',
        'blog': {'name': 'example', 'title': 'Example', 'description': '', 'posts': TOTAL_POSTS},
    }


@pytest.mark.parametrize('args', [[], ['--likes'], ['--period=20200913Z']], ids=['posts', 'likes', 'period'])
def test_reuse_json_processes_all_posts(tmp_path, monkeypatch, args) -> None:
    (tmp_path / 'config.json').write_text(json.dumps({'oauth_consumer_key': 'x', 'disable_discord_notice': True}))
    json_dir = tmp_path / 'example' / 'json'
    json_dir.mkdir(parents=True)
    for n in range(1, TOTAL_POSTS + 1):
        (json_dir / f'{n}.json').write_text(json.dumps(make_post(n)))

    monkeypatch.setattr(tb_main.platformdirs, 'user_config_dir', lambda *a, **kw: str(tmp_path))
    monkeypatch.setattr(tb_main.multiprocessing, 'set_start_method', lambda *a: None)  # can only be called once
    monkeypatch.setattr(tb_main, 'root_folder', str(tmp_path))
    monkeypatch.setattr(sys, 'argv', ['tumblr-backup', '--reuse-json', '--no-get', *args, 'example'])

    assert tb_main.main() == 0
    assert len(list((tmp_path / 'example' / 'posts').glob('*.html'))) == TOTAL_POSTS
