"""Tests for members, loans and the rules that connect them to books."""

import sys
from datetime import date, timedelta

TODAY = date.today()


def days_ago(n: int) -> str:
    return (TODAY - timedelta(days=n)).isoformat()


def add_book(client, title="Book"):
    r = client.post("/books", json={"title": title, "authors": "Author"})
    assert r.status_code == 201, r.text
    return r.json()


def add_member(client, n=1, **extra):
    body = {"name": f"Sample Member {n}", "email": f"sample{n}@example.com", **extra}
    r = client.post("/members", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def lend(client, book, member, **extra):
    r = client.post("/loans", json={"book_id": book["id"], "member_id": member["id"], **extra})
    assert r.status_code == 201, r.text
    return r.json()


# ---------- Members ----------


def test_create_member_defaults(client):
    m = add_member(client, email="Sample1@Example.COM")
    assert m["email"] == "sample1@example.com"
    assert m["joined_on"] == TODAY.isoformat()
    assert m["open_loans"] == 0
    assert client.get(f"/members/{m['id']}").json()["name"] == "Sample Member 1"


def test_member_email_must_be_valid_and_unique(client):
    add_member(client, 1)
    r = client.post("/members", json={"name": "X", "email": "SAMPLE1@example.com"})
    assert r.status_code == 409
    assert "already exists" in r.json()["detail"]
    assert client.post("/members", json={"name": "X", "email": "not-an-email"}).status_code == 422
    assert client.post("/members", json={"email": "x@example.com"}).status_code == 422


def test_list_members_search_and_filter(client):
    a = add_member(client, 1)
    add_member(client, 2)
    add_member(client, 3, name="Another Person")
    lend(client, add_book(client), a)

    page = client.get("/members").json()
    assert page["total"] == 3
    assert client.get("/members", params={"q": "another"}).json()["total"] == 1
    assert client.get("/members", params={"q": "sample2@"}).json()["total"] == 1
    out = client.get("/members", params={"has_open_loans": True}).json()
    assert [m["id"] for m in out["items"]] == [a["id"]]
    assert out["items"][0]["open_loans"] == 1
    assert client.get("/members", params={"has_open_loans": False}).json()["total"] == 2
    by_name = client.get("/members", params={"sort": "name"}).json()["items"]
    assert by_name[0]["name"] == "Another Person"


def test_update_member(client):
    m = add_member(client, 1)
    add_member(client, 2)
    r = client.patch(f"/members/{m['id']}", json={"name": "Renamed"})
    assert r.status_code == 200 and r.json()["name"] == "Renamed"
    assert client.patch(f"/members/{m['id']}", json={"email": "sample2@example.com"}).status_code == 409
    assert client.patch(f"/members/{m['id']}", json={"name": None}).status_code == 422
    assert client.patch("/members/999", json={"name": "X"}).status_code == 404


def test_delete_member_with_books_out_is_refused(client):
    m = add_member(client)
    loan = lend(client, add_book(client), m)
    r = client.delete(f"/members/{m['id']}")
    assert r.status_code == 409
    assert "still has 1 book(s) out" in r.json()["detail"]

    client.post(f"/loans/{loan['id']}/return")
    assert client.delete(f"/members/{m['id']}").status_code == 204
    assert client.get(f"/members/{m['id']}").status_code == 404
    # Their returned loans go with them.
    assert client.get(f"/loans/{loan['id']}").status_code == 404


# ---------- Loans ----------


def test_lend_a_book(client):
    book, member = add_book(client, "Dune"), add_member(client)
    loan = lend(client, book, member)
    assert loan["loaned_on"] == TODAY.isoformat()
    assert loan["due_on"] == (TODAY + timedelta(days=14)).isoformat()
    assert loan["returned_on"] is None
    assert loan["overdue"] is False
    assert loan["book"]["title"] == "Dune"
    assert loan["member"]["name"] == "Sample Member 1"

    assert client.get(f"/books/{book['id']}").json()["on_loan"] is True
    assert client.get(f"/members/{member['id']}").json()["open_loans"] == 1


def test_lend_needs_existing_book_and_member(client):
    book, member = add_book(client), add_member(client)
    r = client.post("/loans", json={"book_id": 999, "member_id": member["id"]})
    assert r.status_code == 404 and r.json()["detail"] == "Book 999 not found"
    r = client.post("/loans", json={"book_id": book["id"], "member_id": 999})
    assert r.status_code == 404 and r.json()["detail"] == "Member 999 not found"


def test_book_cannot_be_lent_twice(client):
    book = add_book(client)
    loan = lend(client, book, add_member(client, 1))
    r = client.post("/loans", json={"book_id": book["id"], "member_id": add_member(client, 2)["id"]})
    assert r.status_code == 409
    assert f"already on loan (loan {loan['id']}" in r.json()["detail"]


def test_lend_date_rules(client):
    book, member = add_book(client), add_member(client)
    ids = {"book_id": book["id"], "member_id": member["id"]}
    tomorrow = (TODAY + timedelta(days=1)).isoformat()
    assert client.post("/loans", json={**ids, "loaned_on": tomorrow}).status_code == 422
    r = client.post("/loans", json={**ids, "loaned_on": days_ago(5), "due_on": days_ago(6)})
    assert r.status_code == 422
    loan = lend(client, book, member, loaned_on=days_ago(5), due_on=days_ago(1))
    assert loan["overdue"] is True


def test_return_a_book(client):
    book, member = add_book(client), add_member(client)
    loan = lend(client, book, member)
    r = client.post(f"/loans/{loan['id']}/return")
    assert r.status_code == 200
    assert r.json()["returned_on"] == TODAY.isoformat()
    assert client.get(f"/books/{book['id']}").json()["on_loan"] is False
    assert client.get(f"/members/{member['id']}").json()["open_loans"] == 0

    again = client.post(f"/loans/{loan['id']}/return")
    assert again.status_code == 409
    # Once returned, the book can be lent again.
    lend(client, book, member)


def test_return_date_rules(client):
    loan = lend(client, add_book(client), add_member(client), loaned_on=days_ago(10))
    url = f"/loans/{loan['id']}/return"
    assert client.post(url, json={"returned_on": days_ago(11)}).status_code == 422
    future = (TODAY + timedelta(days=1)).isoformat()
    assert client.post(url, json={"returned_on": future}).status_code == 422
    r = client.post(url, json={"returned_on": days_ago(3)})
    assert r.status_code == 200 and r.json()["returned_on"] == days_ago(3)


def test_renew_by_changing_due_date(client):
    loan = lend(client, add_book(client), add_member(client), loaned_on=days_ago(20))
    assert loan["overdue"] is True
    new_due = (TODAY + timedelta(days=7)).isoformat()
    r = client.patch(f"/loans/{loan['id']}", json={"due_on": new_due})
    assert r.status_code == 200
    assert r.json()["due_on"] == new_due and r.json()["overdue"] is False

    assert client.patch(f"/loans/{loan['id']}", json={"due_on": days_ago(21)}).status_code == 422
    client.post(f"/loans/{loan['id']}/return")
    assert client.patch(f"/loans/{loan['id']}", json={"due_on": new_due}).status_code == 409


def test_list_loans_filters(client):
    m1, m2 = add_member(client, 1), add_member(client, 2)
    b1, b2, b3 = add_book(client, "A"), add_book(client, "B"), add_book(client, "C")
    returned = lend(client, b1, m1, loaned_on=days_ago(30))
    client.post(f"/loans/{returned['id']}/return", json={"returned_on": days_ago(20)})
    overdue = lend(client, b2, m1, loaned_on=days_ago(20))
    current = lend(client, b3, m2)

    def ids(**params):
        return [loan["id"] for loan in client.get("/loans", params=params).json()["items"]]

    # Newest first.
    assert ids() == [current["id"], overdue["id"], returned["id"]]
    assert ids(status="open") == [current["id"], overdue["id"]]
    assert ids(status="overdue") == [overdue["id"]]
    assert ids(status="returned") == [returned["id"]]
    assert ids(member_id=m1["id"]) == [overdue["id"], returned["id"]]
    assert ids(book_id=b3["id"]) == [current["id"]]
    assert ids(member_id=m1["id"], status="open") == [overdue["id"]]
    assert client.get("/loans", params={"status": "lost"}).status_code == 422


def test_books_available_filter(client):
    a, b = add_book(client, "On shelf"), add_book(client, "Lent out")
    lend(client, b, add_member(client))
    assert [x["id"] for x in client.get("/books", params={"available": True}).json()["items"]] == [a["id"]]
    assert [x["id"] for x in client.get("/books", params={"available": False}).json()["items"]] == [b["id"]]


def test_delete_book_on_loan_is_refused(client):
    book = add_book(client)
    loan = lend(client, book, add_member(client))
    assert client.delete(f"/books/{book['id']}").status_code == 409
    client.post(f"/loans/{loan['id']}/return")
    assert client.delete(f"/books/{book['id']}").status_code == 204
    assert client.get(f"/loans/{loan['id']}").status_code == 404


def test_delete_loan(client):
    book = add_book(client)
    loan = lend(client, book, add_member(client))
    assert client.delete(f"/loans/{loan['id']}").status_code == 204
    assert client.get(f"/loans/{loan['id']}").status_code == 404
    assert client.get(f"/books/{book['id']}").json()["on_loan"] is False


def test_openapi_describes_loans_status_param(client):
    spec = client.get("/openapi.json").json()
    params = [p["name"] for p in spec["paths"]["/loans"]["get"]["parameters"]]
    assert "status" in params and "status_" not in params


# ---------- Seed script ----------


def test_seed_adds_books_and_clearly_fake_samples(client, monkeypatch, capsys):
    from scripts import seed

    monkeypatch.setattr(sys, "argv", ["seed"])
    seed.main()
    assert "Loaded 10014 books" in capsys.readouterr().out

    members = client.get("/members", params={"limit": 100}).json()
    assert members["total"] == 8
    assert all(m["name"].startswith("Sample Member ") for m in members["items"])
    assert all(m["email"].endswith("@example.com") for m in members["items"])

    def total(status):
        return client.get("/loans", params={"status": status}).json()["total"]

    assert total("all") == 11
    assert total("returned") == 4
    assert total("open") == 7
    assert total("overdue") == 3

    # Running it again adds nothing.
    seed.main()
    assert "no sample members or loans were added" in capsys.readouterr().out
    assert client.get("/members").json()["total"] == 8
