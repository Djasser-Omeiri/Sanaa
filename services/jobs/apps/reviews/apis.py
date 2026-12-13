from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView
from sanaa_common.pagination import paginated_response
from sanaa_common.permissions import IsClient

from . import services
from .models import Review


class ReviewCreateSerializer(serializers.Serializer):
    rating = serializers.IntegerField(min_value=1, max_value=5)
    comment = serializers.CharField(required=False, allow_blank=True, default="")

    class Meta:
        ref_name = "ReviewCreateInput"


class ReviewOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = Review
        fields = [
            "id",
            "request_id",
            "client_user_id",
            "worker_user_id",
            "rating",
            "comment",
            "created_at",
            "updated_at",
        ]
        ref_name = "Review"


class ReviewPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = ReviewOutputSerializer(many=True)

    class Meta:
        ref_name = "ReviewPage"


class CreateReviewApi(APIView):
    permission_classes = [IsClient]

    @extend_schema(operation_id="request_review_get", responses={200: ReviewOutputSerializer})
    def get(self, request, request_id: int):
        """The review the client left on this request, or 404 if there is none yet."""
        review = services.get_review_for_request(
            request_id=request_id, client_user_id=request.user.id
        )
        return Response(ReviewOutputSerializer(review).data)

    @extend_schema(
        operation_id="request_review_create",
        request=ReviewCreateSerializer,
        responses={201: ReviewOutputSerializer},
    )
    def post(self, request, request_id: int):
        serializer = ReviewCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        review = services.create_review(
            request_id=request_id,
            client_user_id=request.user.id,
            **serializer.validated_data,
        )
        return Response(ReviewOutputSerializer(review).data, status=status.HTTP_201_CREATED)


class WorkerReviewListApi(APIView):
    @extend_schema(
        operation_id="worker_reviews_list",
        parameters=[
            OpenApiParameter("limit", int, description="How many reviews (default 20, max 100)"),
            OpenApiParameter("offset", int, description="How many reviews to skip"),
        ],
        responses={200: ReviewPageSerializer},
    )
    def get(self, request, worker_id: int):
        reviews = services.list_reviews_for_worker(worker_id=worker_id)
        return paginated_response(
            request=request,
            view=self,
            queryset=reviews,
            serializer_class=ReviewOutputSerializer,
        )
