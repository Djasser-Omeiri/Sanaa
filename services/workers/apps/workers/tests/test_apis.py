from datetime import timedelta
from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from apps.workers import services
from apps.workers.models import PortfolioPost, PostPhoto, Trade
from tests import fake_auth

PASSWORD = "Str0ng-Pass-2026"

pytestmark = pytest.mark.django_db


@pytest.fixture
def media_root(tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    return tmp_path


def make_photos(count: int = 3):
    image = BytesIO()
    Image.new("RGB", (1, 1), "white").save(image, format="PNG")
    content = image.getvalue()
    return [
        SimpleUploadedFile(f"photo-{index}.png", content, content_type="image/png")
        for index in range(count)
    ]


def authenticate(api_client, *, role: str = "worker", phone: str = "0555000001"):
    result = fake_auth.register_user(
        full_name=f"{role.title()} User", password=PASSWORD, role=role, phone=phone
    )
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {result.access}")
    return result.user


def profile_payload(**over):
    data = {
        "bio": "I repair pipes.",
        "base_latitude": "36.753800",
        "base_longitude": "3.058900",
        "search_radius_km": 15,
        "trade_ids": [Trade.objects.get(name="Plumber").id],
    }
    data.update(over)
    return data


def create_profile(api_client):
    response = api_client.post(reverse("worker-profile"), profile_payload(), format="json")
    assert response.status_code == 201
    return response


def create_post(api_client, **over):
    data = {
        "title": "Bathroom pipes",
        "description": "Fixed a leaking pipe.",
        "photos": make_photos(),
    }
    data.update(over)
    response = api_client.post(reverse("worker-posts"), data, format="multipart")
    assert response.status_code == 201
    return response


def authenticate_staff(api_client, *, phone: str = "0555000099"):
    user = fake_auth.register_user(
        full_name="Staff User", password=PASSWORD, role="worker", phone=phone
    ).user
    fake_auth.add_role(user, "staff")
    access, _ = fake_auth.issue_tokens(user=user)
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    return user


def test_trades_requires_authentication(api_client):
    assert api_client.get(reverse("trades")).status_code == 401


def test_authenticated_user_can_list_trades(api_client):
    authenticate(api_client)
    response = api_client.get(reverse("trades"))
    assert response.status_code == 200
    assert {trade["name"] for trade in response.data} >= {"Plumber", "Electrician"}


def test_worker_can_create_read_and_update_profile(api_client):
    user = authenticate(api_client)
    url = reverse("worker-profile")

    created = api_client.post(url, profile_payload(), format="json")
    assert created.status_code == 201
    assert created.data["user_id"] == user.id
    assert created.data["search_radius_km"] == 15
    assert [trade["name"] for trade in created.data["trades"]] == ["Plumber"]

    fetched = api_client.get(url)
    assert fetched.status_code == 200
    assert fetched.data["bio"] == "I repair pipes."

    carpenter = Trade.objects.get(name="Carpenter")
    updated = api_client.patch(
        url,
        {"bio": "I build cabinets.", "trade_ids": [carpenter.id], "search_radius_km": 25},
        format="json",
    )
    assert updated.status_code == 200
    assert updated.data["bio"] == "I build cabinets."
    assert updated.data["search_radius_km"] == 25
    assert [trade["name"] for trade in updated.data["trades"]] == ["Carpenter"]


def test_client_cannot_create_profile(api_client):
    authenticate(api_client, role="client")
    response = api_client.post(reverse("worker-profile"), profile_payload(), format="json")
    assert response.status_code == 403


def test_duplicate_profile_is_409(api_client):
    authenticate(api_client)
    url = reverse("worker-profile")
    assert api_client.post(url, profile_payload(), format="json").status_code == 201
    assert api_client.post(url, profile_payload(), format="json").status_code == 409


def test_unknown_trade_is_404_and_bad_input_is_400(api_client):
    authenticate(api_client)
    url = reverse("worker-profile")
    assert (
        api_client.post(url, profile_payload(trade_ids=[999999]), format="json").status_code == 404
    )
    assert api_client.post(url, profile_payload(trade_ids=[]), format="json").status_code == 400
    assert (
        api_client.post(url, profile_payload(base_latitude="120.000000"), format="json").status_code
        == 400
    )


def test_worker_without_profile_gets_404(api_client):
    authenticate(api_client)
    assert api_client.get(reverse("worker-profile")).status_code == 404


def test_worker_can_create_read_and_update_posts(api_client, media_root):
    authenticate(api_client)
    create_profile(api_client)
    url = reverse("worker-posts")

    created = api_client.post(
        url,
        {
            "title": "Bathroom pipes",
            "description": "Fixed a leaking pipe.",
            "photos": make_photos(),
        },
        format="multipart",
    )
    assert created.status_code == 201
    assert created.data["moderation_status"] == "pending"
    assert len(created.data["photos"]) == 3

    listed = api_client.get(url)
    assert listed.status_code == 200
    assert listed.data["count"] == 1
    assert len(listed.data["results"]) == 1
    assert listed.data["results"][0]["title"] == "Bathroom pipes"

    PortfolioPost.objects.filter(id=created.data["id"]).update(moderation_status="approved")
    updated = api_client.patch(
        url,
        {"post_id": created.data["id"], "title": "Edited title", "photos": make_photos(4)},
        format="multipart",
    )
    assert updated.status_code == 200
    assert updated.data["title"] == "Edited title"
    assert updated.data["moderation_status"] == "pending"
    assert len(updated.data["photos"]) == 4


def test_client_cannot_create_post(api_client, media_root):
    authenticate(api_client, role="client")
    response = api_client.post(
        reverse("worker-posts"),
        {"title": "Not allowed", "description": "Client cannot post.", "photos": make_photos()},
        format="multipart",
    )
    assert response.status_code == 403


def test_post_create_rejects_bad_photos(api_client, media_root):
    authenticate(api_client)
    create_profile(api_client)
    url = reverse("worker-posts")

    too_few = api_client.post(
        url,
        {"title": "Too few", "description": "Only two photos.", "photos": make_photos(2)},
        format="multipart",
    )
    assert too_few.status_code == 400

    not_images = [
        SimpleUploadedFile(f"not-image-{index}.png", b"not an image", content_type="image/png")
        for index in range(3)
    ]
    bad_image = api_client.post(
        url,
        {"title": "Bad image", "description": "Not an image.", "photos": not_images},
        format="multipart",
    )
    assert bad_image.status_code == 400


def test_worker_cannot_update_another_workers_post(api_client, media_root):
    authenticate(api_client, phone="0555000001")
    create_profile(api_client)
    created = api_client.post(
        reverse("worker-posts"),
        {"title": "Owner post", "description": "Owned by first worker.", "photos": make_photos()},
        format="multipart",
    )
    assert created.status_code == 201

    authenticate(api_client, phone="0555000002")
    create_profile(api_client)
    updated = api_client.patch(
        reverse("worker-posts"),
        {"post_id": created.data["id"], "title": "Stolen"},
        format="multipart",
    )
    assert updated.status_code == 404


def test_update_missing_post_is_404(api_client, media_root):
    authenticate(api_client)
    create_profile(api_client)

    updated = api_client.patch(
        reverse("worker-posts"),
        {"post_id": 999999, "title": "Missing"},
        format="multipart",
    )
    assert updated.status_code == 404


def test_worker_deletes_own_post_and_its_photos(
    api_client, media_root, settings, django_capture_on_commit_callbacks
):
    worker = authenticate(api_client)
    profile = create_profile(api_client)
    post = create_post(api_client)
    post_id = post.data["id"]
    profile_id = profile.data["id"]
    user_id = profile.data["user_id"]

    authenticate_staff(api_client)
    assert api_client.post(reverse("staff-post-approve", args=[post_id])).status_code == 200

    authenticate(api_client, role="client", phone="0555000003")
    assert [
        item["id"]
        for item in api_client.get(reverse("public-worker-posts", args=[profile_id])).data
    ] == [post_id]
    assert [
        item["id"]
        for item in api_client.get(reverse("public-worker-profile", args=[profile_id])).data[
            "portfolio"
        ]
    ] == [post_id]

    access, _ = fake_auth.issue_tokens(user=worker)
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    photo_names = list(PortfolioPost.objects.get(id=post_id).photos.values_list("image", flat=True))
    photo_links = [photo["image"] for photo in post.data["photos"]]
    with django_capture_on_commit_callbacks(execute=True):
        response = api_client.delete(reverse("worker-post", args=[post_id]))

    assert response.status_code == 204
    assert not PortfolioPost.objects.filter(id=post_id).exists()
    storage = PostPhoto._meta.get_field("image").storage
    assert all(not storage.exists(name) for name in photo_names)
    assert api_client.get(reverse("worker-posts")).data["count"] == 0
    assert all(api_client.get(link).status_code == 404 for link in photo_links)

    authenticate(api_client, role="client", phone="0555000004")
    assert api_client.get(reverse("public-worker-posts", args=[profile_id])).data == []
    assert (
        api_client.get(reverse("public-worker-profile", args=[profile_id])).data["portfolio"] == []
    )

    settings.INTERNAL_SERVICE_TOKEN = "test-service-token"
    profiles = api_client.get(
        "/internal/workers/profiles",
        {"ids": str(user_id)},
        HTTP_X_SERVICE_TOKEN="test-service-token",
    )
    assert profiles.status_code == 200
    assert profiles.data[0]["portfolio"] == []


def test_worker_cannot_delete_another_workers_post(api_client, media_root):
    authenticate(api_client, phone="0555000001")
    create_profile(api_client)
    post = create_post(api_client)

    authenticate(api_client, phone="0555000002")
    create_profile(api_client)
    response = api_client.delete(reverse("worker-post", args=[post.data["id"]]))

    assert response.status_code == 404
    assert PortfolioPost.objects.filter(id=post.data["id"]).exists()


def test_client_cannot_delete_post(api_client, media_root):
    authenticate(api_client)
    create_profile(api_client)
    post = create_post(api_client)

    authenticate(api_client, role="client", phone="0555000003")
    response = api_client.delete(reverse("worker-post", args=[post.data["id"]]))

    assert response.status_code == 403
    assert PortfolioPost.objects.filter(id=post.data["id"]).exists()


def test_delete_post_requires_login(api_client, media_root):
    authenticate(api_client)
    create_profile(api_client)
    post = create_post(api_client)
    api_client.credentials()

    response = api_client.delete(reverse("worker-post", args=[post.data["id"]]))

    assert response.status_code == 401
    assert PortfolioPost.objects.filter(id=post.data["id"]).exists()


def test_post_list_is_paginated(api_client, media_root):
    authenticate(api_client)
    create_profile(api_client)
    url = reverse("worker-posts")
    for index in range(3):
        created = api_client.post(
            url,
            {
                "title": f"Post {index}",
                "description": "Paginated post.",
                "photos": make_photos(),
            },
            format="multipart",
        )
        assert created.status_code == 201

    page = api_client.get(url, {"limit": 2})
    assert page.status_code == 200
    assert page.data["count"] == 3
    assert len(page.data["results"]) == 2
    assert page.data["next"] is not None


def test_staff_queue_is_oldest_first_and_filters_by_status(api_client, media_root):
    authenticate(api_client)
    create_profile(api_client)
    first = create_post(api_client, title="First post")
    second = create_post(api_client, title="Second post")
    PortfolioPost.objects.filter(id=first.data["id"]).update(
        created_at=timezone.now() - timedelta(days=1)
    )

    authenticate_staff(api_client)
    pending = api_client.get(reverse("staff-posts"))
    assert pending.status_code == 200
    assert [post["title"] for post in pending.data] == ["First post", "Second post"]

    approved = api_client.post(reverse("staff-post-approve", args=[second.data["id"]]))
    assert approved.status_code == 200
    assert approved.data["moderation_status"] == "approved"
    assert [post["title"] for post in api_client.get(reverse("staff-posts")).data] == ["First post"]
    assert [
        post["title"]
        for post in api_client.get(reverse("staff-posts"), {"status": "approved"}).data
    ] == ["Second post"]


def test_staff_can_reject_with_a_reason(api_client, media_root):
    authenticate(api_client)
    create_profile(api_client)
    post = create_post(api_client)

    authenticate_staff(api_client)
    rejected = api_client.post(
        reverse("staff-post-reject", args=[post.data["id"]]),
        {"rejection_reason": "Photos are too dark."},
        format="json",
    )
    assert rejected.status_code == 200
    assert rejected.data["moderation_status"] == "rejected"
    assert rejected.data["rejection_reason"] == "Photos are too dark."


def test_only_staff_can_use_moderation_endpoints(api_client, media_root):
    authenticate(api_client)
    create_profile(api_client)
    post = create_post(api_client)

    assert api_client.get(reverse("staff-posts")).status_code == 403
    assert api_client.post(reverse("staff-post-approve", args=[post.data["id"]])).status_code == 403
    assert (
        api_client.post(reverse("staff-post-reject", args=[post.data["id"]]), {}, format="json")
    ).status_code == 403


def test_public_posts_show_only_approved_posts(api_client, media_root):
    authenticate(api_client)
    profile = create_profile(api_client)
    approved = create_post(api_client, title="Approved post")
    create_post(api_client, title="Pending post")

    authenticate_staff(api_client)
    assert (
        api_client.post(reverse("staff-post-approve", args=[approved.data["id"]])).status_code
        == 200
    )

    authenticate(api_client, role="client", phone="0555000003")
    url = reverse("public-worker-posts", args=[profile.data["id"]])
    public = api_client.get(url)
    assert public.status_code == 200
    assert [post["title"] for post in public.data] == ["Approved post"]
    assert api_client.get(reverse("public-worker-posts", args=[999999])).status_code == 404


def test_public_worker_profile_has_score_and_approved_portfolio(api_client, media_root):
    authenticate(api_client)
    profile = create_profile(api_client)
    approved = create_post(api_client, title="Approved post")
    create_post(api_client, title="Pending post")

    authenticate_staff(api_client)
    assert (
        api_client.post(reverse("staff-post-approve", args=[approved.data["id"]])).status_code
        == 200
    )
    services.update_score(user_id=profile.data["user_id"], rating=5)
    services.update_score(user_id=profile.data["user_id"], rating=4)

    authenticate(api_client, role="client", phone="0555000003")
    url = reverse("public-worker-profile", args=[profile.data["id"]])
    public = api_client.get(url)

    assert public.status_code == 200
    assert public.data["full_name"] == "Worker User"
    assert public.data["score"] == 4.5
    assert public.data["review_count"] == 2
    assert [post["title"] for post in public.data["portfolio"]] == ["Approved post"]
    assert "base_latitude" not in public.data
    assert "base_longitude" not in public.data
    assert "phone" not in public.data
    assert api_client.get(reverse("public-worker-profile", args=[999999])).status_code == 404


def test_public_worker_profile_requires_login(api_client):
    assert api_client.get(reverse("public-worker-profile", args=[1])).status_code == 401


SEARCH_PARAMS = {"lat": "36.700000", "lng": "3.200000", "radius_km": 20}


def make_search_worker(api_client, *, phone, latitude, longitude, trade_id, staff_phone):
    authenticate(api_client, phone=phone)
    profile = api_client.post(
        reverse("worker-profile"),
        profile_payload(base_latitude=latitude, base_longitude=longitude, trade_ids=[trade_id]),
        format="json",
    )
    assert profile.status_code == 201
    post = create_post(api_client, title="Approved post")
    authenticate_staff(api_client, phone=staff_phone)
    assert api_client.post(reverse("staff-post-approve", args=[post.data["id"]])).status_code == 200
    return profile.data["id"]


def test_client_finds_approved_workers_closest_first(api_client, media_root):
    trade = Trade.objects.get(name="Plumber")
    far = make_search_worker(
        api_client,
        phone="0555000021",
        latitude="36.800000",
        longitude="3.200000",
        trade_id=trade.id,
        staff_phone="0555000091",
    )
    close = make_search_worker(
        api_client,
        phone="0555000022",
        latitude="36.710000",
        longitude="3.200000",
        trade_id=trade.id,
        staff_phone="0555000092",
    )

    authenticate(api_client, role="client", phone="0555000001")
    response = api_client.get(reverse("worker-search"), {**SEARCH_PARAMS, "trade": trade.id})

    assert response.status_code == 200
    assert response.data["count"] == 2
    results = response.data["results"]
    assert [worker["id"] for worker in results] == [close, far]
    assert [worker["full_name"] for worker in results] == ["Worker User", "Worker User"]
    assert all("phone" not in worker for worker in results)
    assert results[0]["distance_km"] < results[1]["distance_km"]
    assert results[0]["trades"][0]["id"] == trade.id
    assert "latitude" not in results[0] and "longitude" not in results[0]


def test_worker_search_pagination_continues_in_distance_order(api_client, media_root):
    trade = Trade.objects.get(name="Plumber")
    close = make_search_worker(
        api_client,
        phone="0555000023",
        latitude="36.710000",
        longitude="3.200000",
        trade_id=trade.id,
        staff_phone="0555000093",
    )
    middle = make_search_worker(
        api_client,
        phone="0555000024",
        latitude="36.750000",
        longitude="3.200000",
        trade_id=trade.id,
        staff_phone="0555000094",
    )
    far = make_search_worker(
        api_client,
        phone="0555000025",
        latitude="36.790000",
        longitude="3.200000",
        trade_id=trade.id,
        staff_phone="0555000095",
    )

    authenticate(api_client, role="client", phone="0555000001")
    params = {**SEARCH_PARAMS, "trade": trade.id, "limit": 2}
    page1 = api_client.get(reverse("worker-search"), params).data
    page2 = api_client.get(reverse("worker-search"), {**params, "offset": 2}).data

    assert [worker["id"] for worker in page1["results"] + page2["results"]] == [
        close,
        middle,
        far,
    ]


def test_worker_search_fetches_names_in_one_batch_per_page(api_client, media_root):
    trade = Trade.objects.get(name="Plumber")
    for phone, latitude, staff_phone in [
        ("0555000031", "36.710000", "0555000096"),
        ("0555000032", "36.720000", "0555000097"),
        ("0555000033", "36.730000", "0555000098"),
    ]:
        make_search_worker(
            api_client,
            phone=phone,
            latitude=latitude,
            longitude="3.200000",
            trade_id=trade.id,
            staff_phone=staff_phone,
        )

    authenticate(api_client, role="client", phone="0555000001")
    params = {**SEARCH_PARAMS, "trade": trade.id}

    with CaptureQueriesContext(connection) as one_result_queries:
        one_result = api_client.get(reverse("worker-search"), {**params, "limit": 1})
    with CaptureQueriesContext(connection) as three_result_queries:
        three_results = api_client.get(reverse("worker-search"), {**params, "limit": 3})

    assert one_result.status_code == three_results.status_code == 200
    assert [worker["full_name"] for worker in three_results.data["results"]] == [
        "Worker User",
        "Worker User",
        "Worker User",
    ]
    assert len(three_result_queries) == len(one_result_queries)


def test_worker_search_validates_query_params(api_client):
    trade = Trade.objects.get(name="Plumber")
    authenticate(api_client, role="client")

    assert api_client.get(reverse("worker-search")).status_code == 400
    assert (
        api_client.get(reverse("worker-search"), {**SEARCH_PARAMS, "trade": 999999}).status_code
        == 404
    )
    assert (
        api_client.get(
            reverse("worker-search"), {**SEARCH_PARAMS, "trade": trade.id, "radius_km": 0}
        ).status_code
        == 400
    )
    assert (
        api_client.get(
            reverse("worker-search"), {**SEARCH_PARAMS, "trade": trade.id, "lat": 100}
        ).status_code
        == 400
    )


def test_worker_search_is_client_only(api_client):
    trade = Trade.objects.get(name="Plumber")
    authenticate(api_client, phone="0555000026")
    assert (
        api_client.get(reverse("worker-search"), {**SEARCH_PARAMS, "trade": trade.id}).status_code
        == 403
    )

    api_client.credentials()
    assert (
        api_client.get(reverse("worker-search"), {**SEARCH_PARAMS, "trade": trade.id}).status_code
        == 401
    )
