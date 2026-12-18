from datetime import datetime, timedelta, timezone
from dataclasses import replace

import pytest

from mohyla.config import load_config
from mohyla.models import Item, Person
from mohyla.rank import (canonical_url, categorize, dedupe, drop_repeats, is_relevant, rank,
                         score, select_digest)

NOW = datetime(2026, 11, 4, 6, 0, tzinfo=timezone.utc)
CFG = load_config()


def mk(url="https://a.ua/x", title="t", text="", source="s", kind="media",
       hours=1.0, **kw) -> Item:
    return Item(url=url, title=title, text=text, source=source, kind=kind,
                published=NOW - timedelta(hours=hours), **kw)


@pytest.mark.parametrize("title", [
    "Могилянка відкриває нову програму", "Науковці Києво-Могилянської академії",
    "Kyiv-Mohyla Academy hosts forum", "Новини НаУКМА", "kmbs запускає курс",
])
def test_relevant_positive(title):
    assert is_relevant(mk(title=title), CFG["relevance_patterns"])


@pytest.mark.parametrize("title", [
    "Братська могила на Лук'янівці", "Mohylev weather", "Укманія — новий бренд",
])
def test_relevant_negative(title):
    assert not is_relevant(mk(title=title), CFG["relevance_patterns"])


@pytest.mark.parametrize("text", [
    "Катерина Могилянка мала отримати 120 000 злотих посагу",
    "Раїна Могилянка-Вишневецька заснувала монастир", "княжна Могилянка вийшла заміж",
])
def test_mohyla_family_is_not_the_university(text):
    assert not is_relevant(mk(title="Історія", text=text), CFG["relevance_patterns"],
                           CFG["relevance_exclude_patterns"])


def test_excluded_phrase_does_not_hide_a_real_mention():
    text = "Лекцію про Раїну Могилянку прочитали в Могилянці"
    assert is_relevant(mk(title="Історія", text="У навчанні Могилянка допомагає"),
                       CFG["relevance_patterns"], CFG["relevance_exclude_patterns"])
    assert is_relevant(mk(title="Історія", text=text), CFG["relevance_patterns"],
                       CFG["relevance_exclude_patterns"])


def test_relevant_uses_text():
    assert is_relevant(mk(title="Новина", text="випускниця Могилянки"),
                       CFG["relevance_patterns"])


def test_categorize():
    cats = CFG["categories"]
    assert categorize(mk(title="Випускниця отримала премію"), cats) == "achievement"
    assert categorize(mk(title="Нове дослідження клімату"), cats) == "science"
    assert categorize(mk(title="Студенти провели толоку"), cats) == "students"
    assert categorize(mk(title="Відкрили нову каву"), cats) == "community"


def test_canonical_url():
    a = canonical_url("https://Ukma.edu.ua/news/1/?utm_source=x&id=5#top")
    assert a == canonical_url("https://ukma.edu.ua/news/1?id=5")


def test_dedupe_by_url_keeps_one_with_also():
    a = mk(url="https://x.ua/n/1?utm_source=fb", title="A", source="s1", score=2.0)
    b = mk(url="https://x.ua/n/1/", title="Зовсім інше", source="s2", score=1.0)
    out = dedupe([a, b])
    assert len(out) == 1
    assert out[0].source == "s1"
    assert out[0].extra["also"] == [{"source": "s2", "url": "https://x.ua/n/1/"}]
    assert a.extra == {}  # input untouched


def test_dedupe_by_title_similarity_and_kind_tiebreak():
    t1 = "Випускниця Могилянки отримала Шевченківську премію 2026 року"
    t2 = "Випускниця Могилянки отримала Шевченківську премію 2026 року!"
    soc = mk(url="https://t.me/a/1", title=t1, source="tg", kind="social", score=3.0)
    off = mk(url="https://ukma.edu.ua/1", title=t2, source="ukma", kind="official", score=3.0)
    med = mk(url="https://other.ua/z", title="Інша тема зовсім", source="m", score=1.0)
    out = dedupe([soc, off, med])
    assert len(out) == 2
    keep = [i for i in out if i.title in (t1, t2)][0]
    assert keep.kind == "official"
    assert keep.extra["also"][0]["source"] == "tg"


def test_dedupe_higher_score_wins_over_kind():
    t = "Могилянка увійшла до рейтингу QS найкращих університетів"
    soc = mk(url="https://t.me/a/2", title=t, kind="social", source="tg", score=5.0)
    off = mk(url="https://ukma.edu.ua/2", title=t, kind="official", source="u", score=1.0)
    assert dedupe([off, soc])[0].kind == "social"


FB_POST = mk(url="https://facebook.com/kma.pro/posts/pfbid0abc", title="«Україна є там, де є українці»",
             text="«Україна є там, де є українці» Справжнім уособленням цих слів є президентка "
                  "Kyiv Mohyla Foundation of America Marta Farion", source="facebook:kma.pro")


def test_repeat_with_new_url_and_similar_title_dropped():
    tail = ", народними депутатами та представниками Уряду зустрілися з керівниками громад"
    old = mk(url="https://t.me/k/1", title="Разом із Прем’єр-міністром України Сергієм Корецьким" + tail)
    new = mk(url="https://facebook.com/k/posts/2",
             title="Разом із Прем’єр-міністром України Сергій Корецький" + tail)
    assert drop_repeats([new], [old]) == []


def test_truncated_crosspost_title_matches_earlier_post_text():
    insta = mk(url="https://www.instagram.com/p/Df1", title="Україна є там, де є українці» Справжнім уособленням цих слів є ...",
               text="Могилянка об'єднує — навіть за тисячі кілометрів від Києва!", source="web:instagram.com")
    assert drop_repeats([insta], [FB_POST]) == []
    assert len(dedupe([insta, FB_POST])) == 1  # same rule inside one issue


def test_new_story_survives_and_short_titles_do_not_match_text():
    fresh = mk(url="https://ukma.edu.ua/9", title="Могилянка відкрила нову лабораторію штучного інтелекту")
    short = mk(url="https://x.com/a/status/1", title="Україна є там")
    assert drop_repeats([fresh, short], [FB_POST]) == [fresh, short]


def test_score_ordering():
    people = {"wd:Q1": Person(id="wd:Q1", name_uk="Ім'я", prominence=0.9)}
    w = CFG["weights"]
    ach = mk(title="премія", category="achievement", person_ids=("wd:Q1",), hours=2)
    old = mk(title="x", category="community", hours=60)
    assert score(ach, people, w, NOW) > score(old, people, w, NOW)


def test_score_person_cap():
    w = CFG["weights"]
    ids = tuple(f"p{i}" for i in range(10))
    s3 = score(mk(person_ids=ids[:3], hours=0), {}, w, NOW)
    s10 = score(mk(person_ids=ids, hours=0), {}, w, NOW)
    assert s3 == pytest.approx(s10)


def test_rank_sets_category_score_and_sorts():
    items = [mk(url="https://a.ua/1", title="Студенти Могилянки", hours=30),
             mk(url="https://a.ua/2", title="Могилянка отримала грант", hours=1)]
    out = rank(items, {}, CFG, NOW)
    assert [i.category for i in out] == ["achievement", "students"]
    assert out[0].score >= out[1].score > 0
    assert items[0].score == 0.0


def test_select_digest_source_cap():
    items = [mk(url=f"https://a.ua/{i}", source="big", score=10 - i * 0.1) for i in range(10)]
    items += [mk(url=f"https://b.ua/{i}", source=f"o{i}", score=1.0) for i in range(10)]
    out = select_digest(items, 10)
    assert len(out) == 10
    assert sum(1 for i in out if i.source == "big") <= 4


def test_select_digest_min_achievements():
    items = [mk(url=f"https://a.ua/{i}", source=f"s{i}", score=10.0, category="community")
             for i in range(10)]
    items += [mk(url=f"https://b.ua/{i}", source=f"t{i}", score=0.1, category="achievement")
              for i in range(3)]
    out = select_digest(items, 6)
    assert len(out) == 6
    assert sum(1 for i in out if i.category == "achievement") == 3
    assert out == sorted(out, key=lambda i: -i.score)


def test_select_digest_small_input():
    items = [mk(url="https://a.ua/1", source="x", score=1.0)]
    assert len(select_digest(items, 30)) == 1


def test_keep_reason_weight_prefers_explicit_mention():
    from datetime import datetime, timezone
    from mohyla.models import Item
    from mohyla.rank import score
    now = datetime(2026, 11, 5, tzinfo=timezone.utc)
    w = {"kind": {"media": 1.0}, "keep_reason": {"keyword": 2.0, "body": 0.5}}
    mk = lambda r: Item(url="https://e.com", title="t", text="", source="s", kind="media",
                        published=now, extra={"keep_reason": r})
    assert score(mk("keyword"), {}, w, now) > score(mk("body"), {}, w, now)


def test_select_digest_family_cap_is_hard():
    web = [mk(url=f"https://x.com/{i}", source=f"web:x{i}.com", score=10.0) for i in range(20)]
    news = [mk(url=f"https://n.ua/{i}", source=f"gnews:n{i}", score=1.0) for i in range(5)]
    out = select_digest(web + news, 20, {"web": 0.25})
    assert sum(1 for i in out if i.source.startswith("web:")) == 5
    assert len(out) == 10  # not refilled with web when other sources run out


def test_dedupe_merges_identical_text():
    body = "Могилянка відкрила нову лабораторію штучного інтелекту для студентів і викладачів університету в Києві цього тижня"
    a = mk(url="https://a.ua/1", title="Перша назва", score=2.0)
    b = mk(url="https://b.ua/2", title="Зовсім інша назва", score=1.0)
    out = dedupe([replace(a, text=body), replace(b, text=body)])
    assert len(out) == 1 and out[0].extra["also"][0]["url"] == "https://b.ua/2"


def test_dedupe_keeps_short_equal_texts_apart():
    a, b = mk(url="https://a.ua/1", title="Перша назва"), mk(url="https://b.ua/2", title="Інша назва")
    assert len(dedupe([replace(a, text="Фото"), replace(b, text="Фото")])) == 2


SKYFALL = [
    "Виробник дронів SkyFall відкрив лабораторію FPV Innovation Space у Могилянці. Що там буде для студентів",
    "Українська SkyFall відкрила лабораторію FPV-дронів у НаУКМА",
    "SkyFall відкрила в Могилянці лабораторію для збирання та тестування FPV-дронів",
]


def test_dedupe_same_event_in_different_words():
    items = [mk(url=f"https://m{i}.ua/n", title=t, source=f"gnews:M{i}", hours=1 + i, score=3.0 - i)
             for i, t in enumerate(SKYFALL)]
    other = mk(url="https://o.ua/n", title="У Могилянці відкрили лабораторію робототехніки для студентів")
    out = dedupe([*items, other])
    assert len(out) == 2
    assert sorted(a["source"] for a in out[0].extra["also"]) == ["gnews:M1", "gnews:M2"]


def test_same_event_rule_needs_closeness_in_time():
    new = mk(url="https://n.ua/1", title=SKYFALL[1], hours=1)
    old = mk(url="https://o.ua/1", title=SKYFALL[2], hours=24 * 6)   # a week-old story
    assert drop_repeats([new], [old]) == [new]
    assert drop_repeats([new], [replace(old, published=NOW - timedelta(hours=30))]) == []


def test_same_event_rule_skips_two_social_posts():
    bio = "Editor of ibidem book series on Soviet and post Soviet politics and society"
    a = mk(url="https://x.com/u/status/1", title="Analyst at institute. " + bio, kind="social")
    b = mk(url="https://x.com/u/status/2", title="Commentary for magazine. " + bio, kind="social")
    assert len(dedupe([a, b])) == 2


SKYFALL_LATER = [
    "Українська SkyFall відкрила в Могилянці лабораторію для збирання та випробування дронів",
    "SkyFall engineering laboratory for drone and robotics development opened at Kyiv-Mohyla Academy",
    "SkyFall відкрила інженерну лабораторію для роботи з безпілотними системами та робототехнікою в Могилянці",
    "SkyFall has opened a laboratory at Mohyla Academy for assembling and testing FPV drones",
]


def test_dedupe_same_event_across_wording_and_language():
    items = [mk(url=f"https://m{i}.ua/n", title=t, source=f"gnews:M{i}", hours=1 + i, score=5.0 - i)
             for i, t in enumerate([SKYFALL[0], *SKYFALL_LATER])]
    assert len(dedupe(items)) == 1


def test_brand_rule_ignores_platform_names_and_old_items():
    a = mk(url="https://a.ua/1", title="Випускниця Могилянки запустила курс на YouTube")
    b = mk(url="https://b.ua/1", title="НаУКМА проведе день відкритих дверей на YouTube")
    assert len(dedupe([a, b])) == 2
    old = mk(url="https://c.ua/1", title=SKYFALL_LATER[1], hours=24 * 4)
    assert drop_repeats([mk(url="https://d.ua/1", title=SKYFALL[1])], [old]) != []
