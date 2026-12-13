from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from sanaa_common.pagination import paginated_response

from . import selectors, services
from .models import Notification


class NotificationOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ["id", "kind", "data", "created_at", "read_at"]
        ref_name = "Notification"


class NotificationPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = NotificationOutputSerializer(many=True)

    class Meta:
        ref_name = "NotificationPage"


class NotificationListApi(APIView):
    """GET notifications: the connected user's notifications, newest first (M4.3)."""

    permission_classes = [IsAuthenticated]

    class QuerySerializer(serializers.Serializer):
        unread = serializers.BooleanField(required=False, default=False)

        class Meta:
            ref_name = "NotificationQuery"

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "unread",
                bool,
                description="When true, return only the unread notifications",
                required=False,
            ),
            OpenApiParameter(
                "limit", int, description="How many notifications (default 20, max 100)"
            ),
            OpenApiParameter("offset", int, description="How many notifications to skip"),
        ],
        responses={200: NotificationPageSerializer},
    )
    def get(self, request):
        query = self.QuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        notifications = selectors.list_notifications_for_user(
            user_id=request.user.id,
            unread=query.validated_data["unread"],
        )
        return paginated_response(
            request=request,
            view=self,
            queryset=notifications,
            serializer_class=NotificationOutputSerializer,
        )


class UnreadCountOutputSerializer(serializers.Serializer):
    count = serializers.IntegerField()

    class Meta:
        ref_name = "UnreadNotificationCount"


class UnreadCountApi(APIView):
    """GET notifications/unread-count: the number for the bell (M4.3)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: UnreadCountOutputSerializer})
    def get(self, request):
        count = selectors.count_unread_notifications(user_id=request.user.id)
        return Response(UnreadCountOutputSerializer({"count": count}).data)


class ReadNotificationApi(APIView):
    """POST notifications/{id}/read: mark one of the user's notifications as read (M4.3)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses={200: NotificationOutputSerializer})
    def post(self, request, notification_id: int):
        notification = services.mark_notification_read(
            notification_id=notification_id, user_id=request.user.id
        )
        return Response(NotificationOutputSerializer(notification).data)


class ReadAllOutputSerializer(serializers.Serializer):
    updated = serializers.IntegerField()

    class Meta:
        ref_name = "ReadAllNotificationsResult"


class ReadAllApi(APIView):
    """POST notifications/read-all: mark all the user's unread notifications as read (M4.3)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses={200: ReadAllOutputSerializer})
    def post(self, request):
        updated = services.mark_all_notifications_read(user_id=request.user.id)
        return Response(ReadAllOutputSerializer({"updated": updated}).data)
