from common.internal import InternalOnly
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_field
from rest_framework import serializers, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.clients import get_user_names
from common.exceptions import NotFound
from common.pagination import DefaultPagination, paginated_response
from common.permissions import IsClient, IsStaff, IsWorker
from common.photo_urls import photo_id_from_token, photo_response, photo_url

from . import selectors, services
from .models import PortfolioPost, PostPhoto, Trade, WorkerProfile

MAX_PHOTO_SIZE_MB = 5
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
MIN_PHOTOS = 3


def validate_photo(image):
    image_format = getattr(getattr(image, "image", None), "format", None)
    if image_format not in ALLOWED_IMAGE_FORMATS:
        raise serializers.ValidationError("Accepted photo formats: JPEG, PNG, WebP.")
    if image.size > MAX_PHOTO_SIZE_MB * 1024 * 1024:
        raise serializers.ValidationError(f"A photo must be at most {MAX_PHOTO_SIZE_MB} MB.")
    return image


class TradeOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = Trade
        fields = ["id", "name"]
        ref_name = "Trade"


class WorkerProfileOutputSerializer(serializers.ModelSerializer):
    trades = TradeOutputSerializer(many=True, read_only=True)

    class Meta:
        model = WorkerProfile
        fields = [
            "id",
            "user_id",
            "bio",
            "base_latitude",
            "base_longitude",
            "search_radius_km",
            "trades",
            "created_at",
            "updated_at",
        ]
        ref_name = "WorkerProfile"


class ProfileCreateSerializer(serializers.Serializer):
    bio = serializers.CharField(required=False, allow_blank=True, default="")
    base_latitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, min_value=-90, max_value=90
    )
    base_longitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, min_value=-180, max_value=180
    )
    search_radius_km = serializers.IntegerField(min_value=1)
    trade_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), allow_empty=False
    )

    class Meta:
        ref_name = "WorkerProfileCreateInput"


class ProfileUpdateSerializer(serializers.Serializer):
    bio = serializers.CharField(required=False, allow_blank=True)
    base_latitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, min_value=-90, max_value=90, required=False
    )
    base_longitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, min_value=-180, max_value=180, required=False
    )
    search_radius_km = serializers.IntegerField(min_value=1, required=False)
    trade_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), allow_empty=False, required=False
    )

    class Meta:
        ref_name = "WorkerProfileUpdateInput"


class PostPhotoOutputSerializer(serializers.ModelSerializer):
    image = serializers.SerializerMethodField()  # a signed link to the photo view (A3.2)

    class Meta:
        model = PostPhoto
        fields = ["id", "image"]
        ref_name = "PortfolioPhoto"

    @extend_schema_field(serializers.CharField())
    def get_image(self, photo) -> str:
        return photo_url("post", photo.id)


class PortfolioPostOutputSerializer(serializers.ModelSerializer):
    photos = PostPhotoOutputSerializer(many=True, read_only=True)

    class Meta:
        model = PortfolioPost
        fields = [
            "id",
            "title",
            "description",
            "moderation_status",
            "rejection_reason",
            "reviewed_at",
            "reviewed_by_user_id",
            "photos",
            "created_at",
            "updated_at",
        ]
        ref_name = "PortfolioPost"


class PortfolioPostPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = PortfolioPostOutputSerializer(many=True)

    class Meta:
        ref_name = "PortfolioPostPage"


class PublicWorkerProfileOutputSerializer(serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField()
    trades = TradeOutputSerializer(many=True, read_only=True)
    portfolio = PortfolioPostOutputSerializer(source="approved_posts", many=True)

    class Meta:
        model = WorkerProfile
        fields = [
            "id",
            "user_id",
            "full_name",
            "bio",
            "trades",
            "score",
            "review_count",
            "portfolio",
        ]
        ref_name = "PublicWorkerProfile"

    @extend_schema_field(serializers.CharField())
    def get_full_name(self, profile):
        summary = self.context.get("summary")
        return summary.full_name if summary else ""


class PortfolioPostCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=120)
    description = serializers.CharField(max_length=2000)
    photos = serializers.ListField(
        child=serializers.ImageField(validators=[validate_photo]),
        min_length=MIN_PHOTOS,
        allow_empty=False,
    )

    class Meta:
        ref_name = "PortfolioPostCreateInput"


class PortfolioPostUpdateSerializer(serializers.Serializer):
    post_id = serializers.IntegerField(min_value=1)
    title = serializers.CharField(max_length=120, required=False)
    description = serializers.CharField(max_length=2000, required=False)
    photos = serializers.ListField(
        child=serializers.ImageField(validators=[validate_photo]),
        min_length=MIN_PHOTOS,
        allow_empty=False,
        required=False,
    )

    class Meta:
        ref_name = "PortfolioPostUpdateInput"


class StaffPostQuerySerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=PortfolioPost.ModerationStatus.choices,
        required=False,
        default=PortfolioPost.ModerationStatus.PENDING,
    )

    class Meta:
        ref_name = "StaffPostQuery"


class RejectPostSerializer(serializers.Serializer):
    rejection_reason = serializers.CharField(allow_blank=False, trim_whitespace=True)

    class Meta:
        ref_name = "RejectPostInput"


class WorkerSearchFilterSerializer(serializers.Serializer):
    trade = serializers.IntegerField(min_value=1)
    lat = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-90, max_value=90)
    lng = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-180, max_value=180)
    radius_km = serializers.IntegerField(min_value=1)

    class Meta:
        ref_name = "WorkerSearchFilter"


class WorkerSearchOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(source="profile.id")
    user_id = serializers.IntegerField(source="profile.user_id")
    full_name = serializers.SerializerMethodField()
    bio = serializers.CharField(source="profile.bio")
    trades = TradeOutputSerializer(source="profile.trades", many=True)
    distance_km = serializers.FloatField()

    class Meta:
        ref_name = "WorkerSearchResult"

    @extend_schema_field(serializers.CharField())
    def get_full_name(self, result):
        summary = self.context.get("summaries", {}).get(result.profile.user_id)
        return summary.full_name if summary else ""


class WorkerSearchPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = WorkerSearchOutputSerializer(many=True)

    class Meta:
        ref_name = "WorkerSearchPage"


class TradesApi(APIView):
    @extend_schema(responses={200: TradeOutputSerializer(many=True)})
    def get(self, request):
        trades = selectors.list_trades()
        return Response(TradeOutputSerializer(trades, many=True).data)


class WorkerSearchApi(APIView):
    permission_classes = [IsClient]

    @extend_schema(
        parameters=[
            OpenApiParameter("trade", int, description="Trade id to filter by"),
            OpenApiParameter("lat", float, description="Client latitude"),
            OpenApiParameter("lng", float, description="Client longitude"),
            OpenApiParameter("radius_km", int, description="Search radius in km"),
            OpenApiParameter("limit", int, description="How many workers (default 20, max 100)"),
            OpenApiParameter("offset", int, description="How many workers to skip"),
        ],
        responses={200: WorkerSearchPageSerializer},
    )
    def get(self, request):
        filters = WorkerSearchFilterSerializer(data=request.query_params)
        filters.is_valid(raise_exception=True)
        results = services.search_workers(
            trade_id=filters.validated_data["trade"],
            latitude=filters.validated_data["lat"],
            longitude=filters.validated_data["lng"],
            radius_km=filters.validated_data["radius_km"],
        )
        paginator = DefaultPagination()
        page = paginator.paginate_queryset(results, request, view=self)
        user_ids = [result.profile.user_id for result in page]
        summaries = {uid: get_user_names(user_ids=[uid])[0] for uid in user_ids}
        data = WorkerSearchOutputSerializer(page, many=True, context={"summaries": summaries}).data
        return paginator.get_paginated_response(data)


class WorkerProfileApi(APIView):
    permission_classes = [IsWorker]

    @extend_schema(request=ProfileCreateSerializer, responses={201: WorkerProfileOutputSerializer})
    def post(self, request):
        serializer = ProfileCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        roles = (
            request.auth["roles"]
            if hasattr(request.auth, "__getitem__")
            else request.user.roles.values_list("name", flat=True)
        )
        profile = services.create_profile(
            user_id=request.user.id, roles=roles, **serializer.validated_data
        )
        return Response(WorkerProfileOutputSerializer(profile).data, status=status.HTTP_201_CREATED)

    @extend_schema(responses={200: WorkerProfileOutputSerializer})
    def get(self, request):
        profile = selectors.get_profile(user_id=request.user.id)
        if profile is None:
            raise NotFound("Worker profile not found.")
        return Response(WorkerProfileOutputSerializer(profile).data)

    @extend_schema(request=ProfileUpdateSerializer, responses={200: WorkerProfileOutputSerializer})
    def patch(self, request):
        serializer = ProfileUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        roles = (
            request.auth["roles"]
            if hasattr(request.auth, "__getitem__")
            else request.user.roles.values_list("name", flat=True)
        )
        profile = services.update_profile(
            user_id=request.user.id, roles=roles, **serializer.validated_data
        )
        return Response(WorkerProfileOutputSerializer(profile).data)


class WorkerPostApi(APIView):
    permission_classes = [IsWorker]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    @extend_schema(
        parameters=[
            OpenApiParameter("limit", int, description="How many posts (default 20, max 100)"),
            OpenApiParameter("offset", int, description="How many posts to skip"),
        ],
        responses={200: PortfolioPostPageSerializer},
    )
    def get(self, request):
        posts = selectors.list_posts_for_user(user_id=request.user.id)
        return paginated_response(
            request=request,
            view=self,
            queryset=posts,
            serializer_class=PortfolioPostOutputSerializer,
        )

    @extend_schema(
        request={
            "multipart/form-data": PortfolioPostCreateSerializer,
            "application/json": PortfolioPostCreateSerializer,
        },
        responses={201: PortfolioPostOutputSerializer},
    )
    def post(self, request):
        serializer = PortfolioPostCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        post = services.create_post(user_id=request.user.id, **serializer.validated_data)
        return Response(PortfolioPostOutputSerializer(post).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        request={
            "multipart/form-data": PortfolioPostUpdateSerializer,
            "application/json": PortfolioPostUpdateSerializer,
        },
        responses={200: PortfolioPostOutputSerializer},
    )
    def patch(self, request):
        serializer = PortfolioPostUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        roles = (
            request.auth["roles"]
            if hasattr(request.auth, "__getitem__")
            else request.user.roles.values_list("name", flat=True)
        )
        post = services.update_post(
            user_id=request.user.id, roles=roles, **serializer.validated_data
        )
        return Response(PortfolioPostOutputSerializer(post).data)


class StaffPostApi(APIView):
    permission_classes = [IsStaff]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "status",
                str,
                enum=PortfolioPost.ModerationStatus.values,
                required=False,
            )
        ],
        responses={200: PortfolioPostOutputSerializer(many=True)},
    )
    def get(self, request):
        serializer = StaffPostQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        posts = selectors.list_posts_for_staff(status=serializer.validated_data["status"])
        return Response(PortfolioPostOutputSerializer(posts, many=True).data)


class ApprovePostApi(APIView):
    permission_classes = [IsStaff]

    @extend_schema(request=None, responses={200: PortfolioPostOutputSerializer})
    def post(self, request, post_id: int):
        roles = (
            request.auth["roles"]
            if hasattr(request.auth, "__getitem__")
            else request.user.roles.values_list("name", flat=True)
        )
        post = services.approve_post(post_id=post_id, staff_user_id=request.user.id, roles=roles)
        return Response(PortfolioPostOutputSerializer(post).data)


class RejectPostApi(APIView):
    permission_classes = [IsStaff]

    @extend_schema(request=RejectPostSerializer, responses={200: PortfolioPostOutputSerializer})
    def post(self, request, post_id: int):
        serializer = RejectPostSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        roles = (
            request.auth["roles"]
            if hasattr(request.auth, "__getitem__")
            else request.user.roles.values_list("name", flat=True)
        )
        post = services.reject_post(
            post_id=post_id,
            staff_user_id=request.user.id,
            roles=roles,
            **serializer.validated_data,
        )
        return Response(PortfolioPostOutputSerializer(post).data)


class PublicWorkerProfileApi(APIView):
    @extend_schema(
        operation_id="public_worker_profile_retrieve",
        responses={200: PublicWorkerProfileOutputSerializer},
    )
    def get(self, request, worker_id: int):
        profile = selectors.get_public_profile(profile_id=worker_id)
        if profile is None:
            raise NotFound("Worker profile not found.")
        summary = get_user_names(user_ids=[profile.user_id]).get(profile.user_id)
        return Response(
            PublicWorkerProfileOutputSerializer(profile, context={"summary": summary}).data
        )


class PublicPostsApi(APIView):
    @extend_schema(responses={200: PortfolioPostOutputSerializer(many=True)})
    def get(self, request, worker_id: int):
        if not selectors.profile_exists(profile_id=worker_id):
            raise NotFound("Worker profile not found.")
        posts = selectors.list_approved_posts_for_profile(profile_id=worker_id)
        return Response(PortfolioPostOutputSerializer(posts, many=True).data)


class PostPhotoFileApi(APIView):
    """GET photos/post/{token}: the file of one portfolio photo (A3.2).

    The token is a signed link that the API gave only to a user allowed to see the photo
    (approved posts to any logged-in user, a pending or rejected post to its owner and the
    staff). A forged, changed or expired token gives 404."""

    authentication_classes: list = []  # the link itself is the proof; an <img> sends no JWT
    permission_classes = [AllowAny]

    @extend_schema(exclude=True)
    def get(self, request, token):
        photo_id = photo_id_from_token("post", token)
        photo = selectors.get_post_photo(photo_id=photo_id) if photo_id else None
        if photo is None:
            raise NotFound("Photo not found.")
        return photo_response(photo.image)


# ---- Internal endpoints (M1.2): for other services only, outside /api/v1/ ----
class TradesExistsApi(APIView):
    authentication_classes = []
    permission_classes = [InternalOnly]

    @extend_schema(exclude=True)
    def get(self, request):
        ids = request.query_params.get("ids", "")
        if not ids:
            return Response({"existing": []})
        parts = ids.split(",")
        try:
            trade_ids = [int(part) for part in parts]
        except ValueError:
            from rest_framework import status

            return Response(
                {"error": "ids must be a comma-separated list of positive integers."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        existing = selectors.existing_trade_ids(trade_ids=trade_ids)
        return Response({"existing": list(existing)})


class CanApplyApi(APIView):
    authentication_classes = []
    permission_classes = [InternalOnly]

    @extend_schema(exclude=True)
    def get(self, request, user_id: int, trade_id: int):
        allowed = selectors.can_apply_to_trade(user_id=user_id, trade_id=trade_id)
        return Response({"allowed": allowed})


class SearchAreaApi(APIView):
    authentication_classes = []
    permission_classes = [InternalOnly]

    @extend_schema(exclude=True)
    def get(self, request):
        user_id = request.query_params.get("user_id", "")
        area = selectors.get_search_area(user_id=int(user_id)) if user_id else None
        if area is None:
            from rest_framework import status

            return Response(status=status.HTTP_404_NOT_FOUND)
        return Response(
            {
                "trade_ids": ",".join(str(t) for t in area["trade_ids"]),
                "latitude": str(area["latitude"]),
                "longitude": str(area["longitude"]),
                "radius_km": str(area["radius_km"]),
            }
        )


class ProfilesApi(APIView):
    authentication_classes = []
    permission_classes = [InternalOnly]

    @extend_schema(exclude=True)
    def get(self, request, ids: str):
        user_ids = [int(x) for x in ids.split(",") if x.strip()]
        if not user_ids:
            return Response([])
        profiles = selectors.get_profiles(user_ids=user_ids)
        result = []
        for profile in profiles:
            summary = get_user_names(user_ids=[profile.user_id]).get(profile.user_id)
            result.append(
                {
                    "user_id": profile.user_id,
                    "profile_id": profile.id,
                    "bio": profile.bio,
                    "trade_names": ",".join(t.name for t in profile.trades.all()),
                    "score": profile.score,
                    "review_count": profile.review_count,
                    "user_full_name": summary.get("full_name") if summary else None,
                    "user_phone": summary.get("phone") if summary else None,
                }
            )
        return Response(result)


class WorkerUserApi(APIView):
    authentication_classes = []
    permission_classes = [InternalOnly]

    @extend_schema(exclude=True)
    def get(self, request, profile_id: int):
        profile = selectors.get_profile(profile_id=profile_id)
        if profile is None:
            from rest_framework import status

            return Response(status=status.HTTP_404_NOT_FOUND)
        summary = get_user_names(user_ids=[profile.user_id]).get(profile.user_id)
        return Response(
            {
                "user_id": profile.user_id,
                "full_name": summary.get("full_name") if summary else None,
                "phone": summary.get("phone") if summary else None,
            }
        )
