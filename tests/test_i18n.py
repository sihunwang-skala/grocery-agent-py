"""The English view with a scripted translator: no network, no cost."""
import asyncio

from server import i18n


def test_numbers_share_one_entry_and_failures_stay_korean(monkeypatch):
    monkeypatch.setattr(i18n, '_table', {})
    asked = []

    async def ask(strings):
        asked.extend(strings)
        return ['{0} days ago' if s == '{0}일 전' else 'lost the number' for s in strings]

    first = asyncio.run(i18n.translate(['3일 전', '12일 전', 'plain', '{0}개 남음'.format(4)], ask))
    assert first == ['3 days ago', '12 days ago', 'plain', '4개 남음']
    assert asked == ['{0}일 전', '{0}개 남음']
    assert asyncio.run(i18n.translate(['9일 전'], ask)) == ['9 days ago'] and len(asked) == 2
