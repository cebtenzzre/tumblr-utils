"""The Tumblr API may return fewer posts per request than we ask for."""

import json
import re
import sys
from pathlib import Path

import pytest

from tumblr_backup import main as tb_main

API_PAGE_LIMIT = 20
TOTAL_POSTS = 371
EXPECTED_STARTS = list(range(0, TOTAL_POSTS, API_PAGE_LIMIT))


def make_post(n: int) -> dict:
    return {
        'id': n, 'blog_name': 'example', 'type': 'text',
        'timestamp': 1_600_000_000 + n, 'date': '2020-09-13 12:26:40 GMT',
        'post_url': f'https://example.tumblr.com/post/{n}',
        'short_url': f'https://tmblr.co/{n}', 'tags': [],
        'title': f'Post {n}', 'body': '<p>hi</p>',
        'blog': {'name': 'example', 'title': 'Example', 'description': '', 'posts': TOTAL_POSTS},
    }


def fake_get_resp(self, base, params, headers):
    # Posts are newest first, and the ID of each is its timestamp offset
    before = int(params.get('before', 1_600_000_000 + TOTAL_POSTS + 1)) - 1_600_000_000
    newest = before - 1 - params.get('offset', 0)
    count = min(params['limit'], API_PAGE_LIMIT)
    posts = [make_post(n) for n in range(newest, max(newest - count, 0), -1)]
    resp: dict = {'blog': make_post(1)['blog'], 'posts': posts}
    if posts and posts[-1]['id'] > 1:
        resp['_links'] = {'next': {'query_params': {'before': str(posts[-1]['timestamp'])}}}
    return {'meta': {'status': 200}, 'response': resp}, 200, 'OK'


@pytest.fixture
def run(tmp_path, monkeypatch):
    config = tmp_path / 'config.json'
    config.write_text(json.dumps({'oauth_consumer_key': 'x', 'disable_discord_notice': True}))
    monkeypatch.setattr(tb_main.platformdirs, 'user_config_dir', lambda *a, **kw: str(tmp_path))
    monkeypatch.setattr(tb_main.ApiParser, '_get_resp', fake_get_resp)
    monkeypatch.setattr(tb_main, 'get_avatar', lambda *a, **kw: None)
    monkeypatch.setattr(tb_main, 'get_style', lambda *a, **kw: None)
    monkeypatch.setattr(tb_main.multiprocessing, 'set_start_method', lambda *a: None)  # can only be called once
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(tb_main, 'root_folder', str(tmp_path))

    def _run(*args: str) -> tuple[int, list[str]]:
        statuses: list[str] = []
        monkeypatch.setattr(tb_main.logger, 'status', lambda msg: statuses.append(msg or ''))
        monkeypatch.setattr(sys, 'argv', ['tumblr-backup', *args, 'example'])
        ret = tb_main.main()
        return ret, [s for s in statuses if s.startswith('Getting posts')]

    return _run


def starts(statuses: list[str]) -> list[int]:
    return [int(re.match(r'Getting posts (\d+)', s)[1]) for s in statuses]  # type: ignore[index]


def test_progress_follows_returned_posts(run) -> None:
    ret, statuses = run('--json')
    assert ret == 0
    assert len(list(Path('example/posts').glob('*.html'))) == TOTAL_POSTS
    assert starts(statuses) == EXPECTED_STARTS
    assert statuses[-1] == 'Getting posts 360+ (of 371 expected)\r'


def test_prev_archive_progress(run) -> None:
    """Paging through a previous archive also survives a short final page."""
    assert run('--json')[0] == 0
    ret, statuses = run('--prev-archives', 'example', '-O', 'copy')
    assert ret == 0
    assert len(list(Path('copy/posts').glob('*.html'))) == TOTAL_POSTS
    assert starts(statuses) == [*range(0, TOTAL_POSTS, tb_main.MAX_POSTS), TOTAL_POSTS]
