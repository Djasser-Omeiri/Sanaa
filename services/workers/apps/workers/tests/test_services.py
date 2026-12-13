from decimal import Decimal
from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from PIL import Image
from sanaa_common.exceptions import ApplicationError, Conflict, Forbidden, NotFound

from apps.workers import selectors, services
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


def make_user(*, role: str = "worker", phone: str = "0555000001"):
    return fake_auth.register_user(
        full_name=f"{role.title()} User", password=PASSWORD, role=role, phone=phone
    ).user


def create_profile_for(user, **over):
    data = {
        "bio": "I repair pipes.",
        "base_latitude": Decimal("36.753800"),
        "base_longitude": Decimal("3.058900"),
        "search_radius_km": 15,
        "trade_ids": [Trade.objects.get(name="Plumber").id],
    }
    data.update(over)
    # The roles the user's token would carry, so a client is still refused.
    roles = list(user.roles)
    return services.create_profile(user_id=user.id, roles=roles, **data)


def create_post_for(user, **over):
    data = {
        "title": "Bathroom pipes",
        "description": "Fixed a leaking pipe.",
        "photos": make_photos(),
    }
    data.update(over)
    return services.create_post(user_id=user.id, **data)


def make_staff(*, phone: str = "0555000099"):
    user = fake_auth.register_user(
        full_name="Staff User", password=PASSWORD, role="worker", phone=phone
    ).user
    fake_auth.add_role(user, "staff")
    return user


def test_default_trades_are_created():
    assert set(Trade.objects.values_list("name", flat=True)) >= {
        "Carpenter",
        "Electrician",
        "Mason",
        "Painter",
        "Plumber",
    }


def test_create_profile():
    worker = make_user()
    profile = create_profile_for(worker)

    assert profile.user_id == worker.id
    assert profile.bio == "I repair pipes."
    assert profile.base_latitude == Decimal("36.753800")
    assert profile.base_longitude == Decimal("3.058900")
    assert profile.search_radius_km == 15
    assert profile.score == 0
    assert profile.review_count == 0
    assert list(profile.trades.values_list("name", flat=True)) == ["Plumber"]


def test_cannot_create_two_profiles():
    worker = make_user()
    create_profile_for(worker)
    with pytest.raises(Conflict):
        create_profile_for(worker)


def test_client_cannot_create_worker_profile():
    client = make_user(role="client")
    with pytest.raises(Forbidden):
        create_profile_for(client)


def test_cannot_create_profile_with_unknown_trade():
    worker = make_user()
    with pytest.raises(NotFound):
        create_profile_for(worker, trade_ids=[999999])


def test_cannot_create_profile_without_a_trade():
    worker = make_user()
    with pytest.raises(ApplicationError):
        create_profile_for(worker, trade_ids=[])


def test_update_profile_changes_fields_and_trades():
    worker = make_user()
    profile = create_profile_for(worker)
    carpenter = Trade.objects.get(name="Carpenter")

    updated = services.update_profile(
        roles=["worker"],
        user_id=worker.id,
        bio="Now I build cabinets.",
        base_latitude=Decimal("36.750000"),
        search_radius_km=25,
        trade_ids=[carpenter.id],
    )

    assert updated.bio == "Now I build cabinets."
    assert updated.base_latitude == Decimal("36.750000")
    assert updated.base_longitude == profile.base_longitude
    assert updated.search_radius_km == 25
    assert list(updated.trades.values_list("name", flat=True)) == ["Carpenter"]


def test_update_requires_an_existing_profile():
    worker = make_user()
    with pytest.raises(NotFound):
        services.update_profile(roles=["worker"], user_id=worker.id, bio="Nothing to update.")


def test_update_score_starts_from_the_first_rating():
    worker = make_user()
    create_profile_for(worker)

    updated = services.update_score(user_id=worker.id, rating=4)

    assert updated.score == 4
    assert updated.review_count == 1


def test_update_score_uses_a_review_count_weighted_average():
    worker = make_user()
    create_profile_for(worker)

    services.update_score(user_id=worker.id, rating=5)
    services.update_score(user_id=worker.id, rating=3)
    updated = services.update_score(user_id=worker.id, rating=1)

    assert updated.score == pytest.approx(3)
    assert updated.review_count == 3


def test_update_score_only_changes_one_profile():
    first = make_user()
    second = make_user(phone="0555000002")
    create_profile_for(first)
    create_profile_for(second)

    services.update_score(user_id=first.id, rating=5)
    second_profile = services.update_score(user_id=second.id, rating=2)

    assert second_profile.score == 2
    assert second_profile.review_count == 1


def test_update_score_rejects_ratings_outside_one_to_five():
    worker = make_user()
    create_profile_for(worker)

    with pytest.raises(ApplicationError):
        services.update_score(user_id=worker.id, rating=0)
    with pytest.raises(ApplicationError):
        services.update_score(user_id=worker.id, rating=6)


def test_update_score_requires_an_existing_profile():
    worker = make_user()

    with pytest.raises(NotFound):
        services.update_score(user_id=worker.id, rating=5)


def test_can_apply_to_trade():
    worker = make_user()
    create_profile_for(worker)
    plumber = Trade.objects.get(name="Plumber")
    electrician = Trade.objects.get(name="Electrician")

    assert selectors.can_apply_to_trade(user_id=worker.id, trade_id=plumber.id)
    assert not selectors.can_apply_to_trade(user_id=worker.id, trade_id=electrician.id)


def test_get_search_area():
    worker = make_user()
    create_profile_for(worker)
    area = selectors.get_search_area(user_id=worker.id)

    assert area is not None
    assert area["trade_ids"] == (Trade.objects.get(name="Plumber").id,)
    assert area["latitude"] == Decimal("36.753800")
    assert area["longitude"] == Decimal("3.058900")
    assert area["radius_km"] == 15
    assert selectors.get_search_area(user_id=999999) is None


def test_create_post_starts_pending_with_three_ordered_photos(media_root):
    worker = make_user()
    create_profile_for(worker)

    post = services.create_post(
        user_id=worker.id,
        title="  Bathroom pipes  ",
        description="  Fixed a leaking pipe.  ",
        photos=make_photos(),
    )

    assert post.title == "Bathroom pipes"
    assert post.description == "Fixed a leaking pipe."
    assert post.moderation_status == "pending"
    assert list(post.photos.values_list("position", flat=True)) == [1, 2, 3]
    assert list(selectors.list_posts_for_user(user_id=worker.id)) == [post]


def test_create_post_requires_three_photos(media_root):
    worker = make_user()
    create_profile_for(worker)

    with pytest.raises(ApplicationError):
        services.create_post(
            user_id=worker.id,
            title="Too few photos",
            description="Only two photos.",
            photos=make_photos(2),
        )

    assert not PortfolioPost.objects.exists()


def test_update_post_resubmits_and_replaces_photos(media_root):
    worker = make_user()
    create_profile_for(worker)
    post = services.create_post(
        user_id=worker.id,
        title="Old title",
        description="Old description.",
        photos=make_photos(),
    )
    post.moderation_status = "approved"
    post.rejection_reason = "Old reason"
    post.reviewed_at = timezone.now()
    post.reviewed_by_user_id = 999
    post.save()

    updated = services.update_post(
        user_id=worker.id,
        post_id=post.id,
        title="New title",
        photos=make_photos(4),
    )

    assert updated.title == "New title"
    assert updated.description == "Old description."
    assert updated.moderation_status == "pending"
    assert updated.rejection_reason == ""
    assert updated.reviewed_at is None
    assert updated.reviewed_by_user_id is None
    assert list(updated.photos.values_list("position", flat=True)) == [1, 2, 3, 4]


def test_worker_cannot_edit_another_workers_post(media_root):
    owner = make_user()
    create_profile_for(owner)
    post = services.create_post(
        user_id=owner.id,
        title="Owner post",
        description="Owned by the first worker.",
        photos=make_photos(),
    )
    other = make_user(phone="0555000002")
    create_profile_for(other)

    with pytest.raises(NotFound):
        services.update_post(user_id=other.id, post_id=post.id, title="Stolen")


def test_update_missing_post_is_not_found(media_root):
    worker = make_user()
    create_profile_for(worker)

    with pytest.raises(NotFound):
        services.update_post(user_id=worker.id, post_id=999999, title="Missing")


def test_replaced_photo_files_are_deleted_on_commit(media_root, django_capture_on_commit_callbacks):
    worker = make_user()
    create_profile_for(worker)
    post = services.create_post(
        user_id=worker.id,
        title="Old title",
        description="Old description.",
        photos=make_photos(),
    )
    old_names = [photo.image.name for photo in post.photos.all()]

    with django_capture_on_commit_callbacks(execute=True):
        services.update_post(
            user_id=worker.id,
            post_id=post.id,
            title="New title",
            photos=make_photos(),
        )

    storage = post.photos.model._meta.get_field("image").storage
    assert all(not storage.exists(name) for name in old_names)


def test_delete_post_removes_the_post_and_its_photos_on_commit(
    media_root, django_capture_on_commit_callbacks
):
    worker = make_user()
    create_profile_for(worker)
    post = services.create_post(
        user_id=worker.id,
        title="Old post",
        description="To be deleted.",
        photos=make_photos(),
    )
    photo_names = [photo.image.name for photo in post.photos.all()]

    with django_capture_on_commit_callbacks(execute=True):
        services.delete_post(user_id=worker.id, post_id=post.id)

    assert not PortfolioPost.objects.filter(id=post.id).exists()
    storage = PostPhoto._meta.get_field("image").storage
    assert all(not storage.exists(name) for name in photo_names)


def test_worker_cannot_delete_another_workers_post(media_root):
    owner = make_user()
    create_profile_for(owner)
    post = services.create_post(
        user_id=owner.id,
        title="Owner post",
        description="Owned by the first worker.",
        photos=make_photos(),
    )
    other = make_user(phone="0555000002")
    create_profile_for(other)

    with pytest.raises(NotFound):
        services.delete_post(user_id=other.id, post_id=post.id)

    assert PortfolioPost.objects.filter(id=post.id).exists()


def test_delete_missing_post_is_not_found(media_root):
    worker = make_user()
    create_profile_for(worker)

    with pytest.raises(NotFound):
        services.delete_post(user_id=worker.id, post_id=999999)


def test_approve_pending_post(media_root):
    worker = make_user()
    create_profile_for(worker)
    post = create_post_for(worker)
    staff = make_staff()

    approved = services.approve_post(roles=["staff"], post_id=post.id, staff_user_id=staff.id)

    assert approved.moderation_status == "approved"
    assert approved.rejection_reason == ""
    assert approved.reviewed_at is not None
    assert approved.reviewed_by_user_id == staff.id


def test_reject_pending_post_stores_reason(media_root):
    worker = make_user()
    create_profile_for(worker)
    post = create_post_for(worker)
    staff = make_staff()

    rejected = services.reject_post(
        roles=["staff"],
        post_id=post.id,
        staff_user_id=staff.id,
        rejection_reason="  Photos are too dark.  ",
    )

    assert rejected.moderation_status == "rejected"
    assert rejected.rejection_reason == "Photos are too dark."
    assert rejected.reviewed_at is not None
    assert rejected.reviewed_by_user_id == staff.id


def test_review_requires_pending_post_and_a_reason(media_root):
    worker = make_user()
    create_profile_for(worker)
    post = create_post_for(worker)
    staff = make_staff()

    with pytest.raises(ApplicationError):
        services.reject_post(
            roles=["staff"], post_id=post.id, staff_user_id=staff.id, rejection_reason="  "
        )

    services.approve_post(roles=["staff"], post_id=post.id, staff_user_id=staff.id)
    with pytest.raises(Conflict):
        services.approve_post(roles=["staff"], post_id=post.id, staff_user_id=staff.id)
    with pytest.raises(Conflict):
        services.reject_post(
            roles=["staff"], post_id=post.id, staff_user_id=staff.id, rejection_reason="Too late."
        )


def test_non_staff_cannot_review_a_post(media_root):
    worker = make_user()
    create_profile_for(worker)
    post = create_post_for(worker)

    with pytest.raises(Forbidden):
        services.approve_post(roles=["worker"], post_id=post.id, staff_user_id=worker.id)
    with pytest.raises(Forbidden):
        services.reject_post(
            roles=["worker"],
            post_id=post.id,
            staff_user_id=worker.id,
            rejection_reason="Not allowed.",
        )


def test_resubmit_post_clears_review_fields(media_root):
    worker = make_user()
    create_profile_for(worker)
    post = create_post_for(worker)
    staff = make_staff()
    services.reject_post(
        roles=["staff"], post_id=post.id, staff_user_id=staff.id, rejection_reason="Blurry photos."
    )

    resubmitted = services.resubmit_post(user_id=worker.id, post_id=post.id)

    assert resubmitted.moderation_status == "pending"
    assert resubmitted.rejection_reason == ""
    assert resubmitted.reviewed_at is None
    assert resubmitted.reviewed_by_user_id is None


def test_resubmit_requires_rejected_post(media_root):
    worker = make_user()
    create_profile_for(worker)
    pending = create_post_for(worker)

    with pytest.raises(Conflict):
        services.resubmit_post(user_id=worker.id, post_id=pending.id)

    staff = make_staff()
    approved = create_post_for(worker, title="Approved")
    services.approve_post(roles=["staff"], post_id=approved.id, staff_user_id=staff.id)

    with pytest.raises(Conflict):
        services.resubmit_post(user_id=worker.id, post_id=approved.id)


def test_public_selector_returns_only_approved_posts(media_root):
    worker = make_user()
    profile = create_profile_for(worker)
    approved = create_post_for(worker, title="Approved")
    services.approve_post(
        roles=["staff"], post_id=approved.id, staff_user_id=make_staff(phone="0555000098").id
    )
    create_post_for(worker, title="Pending")

    assert list(selectors.list_approved_posts_for_profile(profile_id=profile.id)) == [approved]


def make_search_worker(phone, latitude, longitude, trade_id, staff=None, status="approved"):
    user = make_user(phone=phone)
    services.create_profile(
        roles=["worker"],
        user_id=user.id,
        base_latitude=Decimal(latitude),
        base_longitude=Decimal(longitude),
        search_radius_km=20,
        trade_ids=[trade_id],
    )
    post = services.create_post(
        user_id=user.id,
        title="Portfolio post",
        description="Work done.",
        photos=make_photos(),
    )
    if status == "approved":
        services.approve_post(roles=["staff"], post_id=post.id, staff_user_id=staff.id)
    elif status == "rejected":
        services.reject_post(
            roles=["staff"],
            post_id=post.id,
            staff_user_id=staff.id,
            rejection_reason="Not good enough.",
        )
    return user


SEARCH_POINT = {"latitude": Decimal("36.700000"), "longitude": Decimal("3.200000")}


def search(trade_id, radius_km=20):
    return services.search_workers(trade_id=trade_id, radius_km=radius_km, **SEARCH_POINT)


def test_search_workers_returns_approved_workers_closest_first(media_root):
    trade = Trade.objects.get(name="Plumber")
    staff = make_staff()
    far = make_search_worker("0555000011", "36.800000", "3.200000", trade.id, staff)
    close = make_search_worker("0555000012", "36.710000", "3.200000", trade.id, staff)

    found = search(trade.id)

    assert [result.profile.user_id for result in found] == [close.id, far.id]
    assert found[0].distance_km < found[1].distance_km


def test_search_workers_requires_an_approved_post(media_root):
    trade = Trade.objects.get(name="Plumber")
    staff = make_staff()
    approved = make_search_worker("0555000013", "36.710000", "3.200000", trade.id, staff)
    make_search_worker("0555000014", "36.710000", "3.200000", trade.id, staff, "pending")
    make_search_worker("0555000015", "36.710000", "3.200000", trade.id, staff, "rejected")

    assert [result.profile.user_id for result in search(trade.id)] == [approved.id]


def test_search_workers_filters_by_trade_and_radius(media_root):
    trade = Trade.objects.get(name="Plumber")
    other_trade = Trade.objects.get(name="Electrician")
    staff = make_staff()
    inside = make_search_worker("0555000016", "36.710000", "3.200000", trade.id, staff)
    make_search_worker("0555000017", "37.000000", "3.200000", trade.id, staff)
    make_search_worker("0555000018", "36.710000", "3.200000", other_trade.id, staff)

    assert [result.profile.user_id for result in search(trade.id, radius_km=2)] == [inside.id]


def test_search_workers_uses_the_circle_not_only_the_bounding_box(media_root):
    trade = Trade.objects.get(name="Plumber")
    staff = make_staff()
    make_search_worker("0555000019", "36.870000", "3.410000", trade.id, staff)

    assert search(trade.id) == []


def test_search_workers_validates_filters():
    trade = Trade.objects.get(name="Plumber")

    with pytest.raises(NotFound):
        search(999999)
    with pytest.raises(ApplicationError):
        services.search_workers(
            trade_id=trade.id,
            latitude=Decimal("91.000000"),
            longitude=SEARCH_POINT["longitude"],
            radius_km=20,
        )
    with pytest.raises(ApplicationError):
        search(trade.id, radius_km=0)
