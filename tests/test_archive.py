"""Parser for archived cohort pages. Fixtures use invented names in the real page layouts."""
from mohyla.people.archive import cohort, cohort_label, faculty_abbr, parse_cohort_page, to_people

OLD_LAYOUT = """<html><head><meta charset="windows-1251"><script>var ie=1;</script></head><body>
Шлях: / випускники / 2003 <b>2003</b><h2>Бакалаврат</h2><h3>Факультет гуманітарних наук</h3>
<p>Тестенко В'ячеслав Валерійович</p><p>Пробна Юлія Віталіївна</p>
<h2>Магістратура</h2><h3>Факультет економічних наук</h3><p>Тестенко В'ячеслав Валерійович</p>
</body></html>""".encode("cp1251")

NEW_LAYOUT = """<html><meta charset="windows-1251"><body>
<a>Бакалаври: Факультет інформатики</a><a>Магістри: Факультет інформатики</a>
<td>Бакалаври</td><td>Факультет інформатики</td><td>Програмна інженерія</td>
<td>1.</td><td>Зразковий Максим Ігорович</td><td>2.</td><td>Макетна Інна Олександрівна</td>
</body></html>""".encode("cp1251")


def test_old_layout_degree_faculty_and_apostrophe():
    grads = parse_cohort_page(OLD_LAYOUT, 2003)
    assert [(g.first, g.degree, g.faculty) for g in grads] == [
        ("В'ячеслав", "бакалавр", "Факультет гуманітарних наук"),
        ("Юлія", "бакалавр", "Факультет гуманітарних наук"),
        ("В'ячеслав", "магістр", "Факультет економічних наук"),
    ]


def test_new_layout_skips_toc_and_numbering_and_reads_specialty():
    grads = parse_cohort_page(NEW_LAYOUT, 2018)
    assert [g.full_name for g in grads] == ["Зразковий Максим Ігорович", "Макетна Інна Олександрівна"]
    assert grads[0].specialty == "Програмна інженерія" and grads[0].degree == "бакалавр"


def test_to_people_merges_degrees_of_one_person():
    people = to_people(parse_cohort_page(OLD_LAYOUT, 2003), source="wayback")
    v = next(p for p in people if p.name_uk == "В'ячеслав Тестенко")
    assert v.prominence == 0.0 and v.aliases == ("Тестенко В'ячеслав Валерійович",)
    assert cohort(v) == ("2003|Факультет гуманітарних наук", "2003|Факультет економічних наук")
    assert len(people) == 2


def test_ids_are_opaque_and_labels_short():
    people = to_people(parse_cohort_page(OLD_LAYOUT, 2003), source="wayback")
    v = next(p for p in people if p.name_uk == "В'ячеслав Тестенко")
    assert v.id.startswith("alumni:") and "тестенко" not in v.id.lower()
    assert cohort_label(v) == "ФГН 2003, ФЕН 2003"
    assert faculty_abbr("Факультет соціальних наук і соціальних технологій") == "ФСНСТ"


def test_cohort_edges_and_chip():
    from mohyla.digest import _person_chip
    from mohyla.people.archive import cohort_edges, without_public
    from mohyla.models import Person
    people = to_people(parse_cohort_page(OLD_LAYOUT, 2003), source="wayback")
    by_id = {p.id: p for p in people}
    edges = cohort_edges(by_id, by_id)
    assert [(e.kind, e.evidence) for e in edges] == [("cohort", ("2003|Факультет гуманітарних наук",))]
    chip = _person_chip(people[0])
    assert "2003" in chip and "alumni:" not in chip
    public = [Person(id="wd:Q1", name_uk="Юлія Пробна")]
    assert [p.name_uk for p in without_public(people, public)] == ["В'ячеслав Тестенко"]


def test_without_public_matches_legal_name_alias():
    from mohyla.models import Person
    from mohyla.people.archive import without_public
    people = to_people(parse_cohort_page(OLD_LAYOUT, 2003), source="wayback")
    pen_name = Person(id="wd:Q2", name_uk="Псевдо Автор", aliases=("Тестенко В'ячеслав Валерійович",))
    assert [p.name_uk for p in without_public(people, [pen_name])] == ["Юлія Пробна"]


# 2002–2005 pages: "Cпеціалісти" starts with a Latin C, the master's list is headed
# "Маґістеріум" (with ґ) and has no faculty headings, kmbs lists follow at the end.
MID_LAYOUT = """<html><meta charset="windows-1251"><body>
<b>2005</b><h2>Бакалаврат</h2><h3>Факультет інформатики</h3><p>Тестенко Олег Петрович</p>
<h2>\u0043пеціалісти</h2><h3>Факультет природничих наук</h3><p>Пробна Ірина Петрівна</p>
<b>2005</b><h2>Маґістеріум</h2><p>Зразковий Іван Іванович</p>
<h2>Маґістри Бізнес-Адміністрування</h2><p>(випускники Києво-Могилянської Бізнес-Школи)</p>
<p>Макетний Петро Петрович</p>
<h2>Спеціалісти “Менеджмент організацій”</h2><p>(випускники Києво-Могилянської Бізнес-Школи)</p>
<p>Взірцева Анна Олегівна</p>
</body></html>""".encode("cp1251")


def test_mid_layout_headings_reset_degree_and_faculty():
    got = [(g.surname, g.degree, g.faculty, g.specialty) for g in parse_cohort_page(MID_LAYOUT, 2005)]
    assert got == [
        ("Тестенко", "бакалавр", "Факультет інформатики", ""),
        ("Пробна", "спеціаліст", "Факультет природничих наук", ""),
        ("Зразковий", "магістр", "", ""),                       # faculty unknown, not inherited
        ("Макетний", "магістр", "Києво-Могилянська бізнес-школа", "Бізнес-адміністрування"),
        ("Взірцева", "спеціаліст", "Києво-Могилянська бізнес-школа", "Менеджмент організацій"),
    ]


def test_corrections_replace_a_persons_records():
    from mohyla.people.archive import apply_corrections, archive_id
    grads = parse_cohort_page(OLD_LAYOUT, 2003)
    pid = archive_id("Тестенко В'ячеслав Валерійович")
    fixed = apply_corrections(grads, {pid: {
        "full_name": "Тестенко В'ячеслав Валерійович",
        "records": [{"year": 2002, "degree": "бакалавр", "faculty": "Факультет гуманітарних і суспільних наук",
                     "specialty": "політологія"},
                    {"year": 2005, "degree": "магістр", "faculty": "Факультет гуманітарних і суспільних наук"}]}})
    v = next(p for p in to_people(fixed, source="wayback") if p.id == pid)
    assert v.description == ("Випускник(ця) НаУКМА: бакалавр 2002, Факультет гуманітарних і суспільних наук; "
                             "магістр 2005, Факультет гуманітарних і суспільних наук")
    assert cohort_label(v) == "ФГСН 2002, ФГСН 2005"
    assert any(g.surname == "Пробна" for g in fixed)              # others untouched
    # a correction for someone missing from the pages adds them
    new_id = archive_id("Новенька Олена Іванівна")
    added = apply_corrections(grads, {new_id: {"full_name": "Новенька Олена Іванівна",
                                               "records": [{"year": 2010, "degree": "магістр"}]}})
    assert any(p.id == new_id for p in to_people(added, source="wayback"))


def test_archive_rebuild_refuses_a_partial_download(monkeypatch, tmp_path):
    from mohyla import cli
    from mohyla.people import archive as arch
    saved = []
    monkeypatch.setattr(arch, "fetch_archive",
                        lambda client, pages, **_: (parse_cohort_page(OLD_LAYOUT, 2003), [2014]))
    monkeypatch.setattr(cli.store, "save_people", lambda *a, **k: saved.append(a))
    assert cli.cmd_archive({"user_agent": "test", "alumni_archive_pages": []}) == 1
    assert saved == []


def test_fetch_archive_cache_skips_pages_already_downloaded(tmp_path, monkeypatch):
    import httpx
    from mohyla.people import archive as arch
    monkeypatch.setattr("mohyla.http.time.sleep", lambda *_: None)
    calls, down = [], {"2004": True}

    def handler(req):
        calls.append(str(req.url))
        if "2004" in str(req.url) and down["2004"]:
            return httpx.Response(503)
        return httpx.Response(200, content=OLD_LAYOUT)
    pages = [{"year": 2003, "ts": "1", "url": "http://x/2003"},
             {"year": 2004, "ts": "1", "url": "http://x/2004"}]
    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        grads, failed = arch.fetch_archive(c, pages, delay=0, cache=tmp_path)
        assert failed == [2004] and len(grads) == 3
        n, down["2004"] = len(calls), False
        grads, failed = arch.fetch_archive(c, pages, delay=0, cache=tmp_path)
    assert failed == [] and len(grads) == 6
    assert all("2004" in u for u in calls[n:])          # 2003 came from the cache
