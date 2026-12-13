from drf_spectacular.utils import (
    OpenApiParameter,
    PolymorphicProxySerializer,
    extend_schema,
    extend_schema_field,
)
from rest_framework import serializers, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from sanaa_common.exceptions import NotFound
from sanaa_common.pagination import paginated_response
from sanaa_common.permissions import IsClient, IsStaff, IsWorker, token_roles
from sanaa_common.photo_urls import photo_id_from_token, photo_response, photo_url

from . import selectors, services
from .models import Application, JobRequest

MAX_PHOTO_SIZE_MB = 5  # proposal from the architecture document, to confirm with the supervisor
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}


def validate_photo(image):
    """Format checks for one uploaded photo. serializers.ImageField already checked (with
    Pillow) that the file is a real image; here we check its format and its size."""
    image_format = getattr(getattr(image, "image", None), "format", None)
    if image_format not in ALLOWED_IMAGE_FORMATS:
        raise serializers.ValidationError("Accepted photo formats: JPEG, PNG, WebP.")
    if image.size > MAX_PHOTO_SIZE_MB * 1024 * 1024:
        raise serializers.ValidationError(f"A photo must be at most {MAX_PHOTO_SIZE_MB} MB.")
    return image


class RequestPhotoOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    image = serializers.SerializerMethodField()  # a signed link to the photo view (A3.2)

    class Meta:
        ref_name = "RequestPhoto"

    @extend_schema_field(serializers.CharField())
    def get_image(self, photo) -> str:
        return photo_url("request", photo.id)


class OwnRequestOutputSerializer(serializers.Serializer):
    """A request as its owner sees it: with the exact location (only the owner gets it)."""

    id = serializers.IntegerField()
    trade_id = serializers.IntegerField()
    description = serializers.CharField()
    latitude = serializers.DecimalField(max_digits=9, decimal_places=6)
    longitude = serializers.DecimalField(max_digits=9, decimal_places=6)
    general_area = serializers.CharField()
    status = serializers.ChoiceField(choices=JobRequest.Status.choices)
    # request moderation: workers only see the request once the staff approved it
    moderation_status = serializers.ChoiceField(choices=JobRequest.ModerationStatus.choices)
    rejection_reason = serializers.CharField(allow_blank=True)
    reviewed_at = serializers.DateTimeField(allow_null=True)
    photos = RequestPhotoOutputSerializer(many=True)
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()

    class Meta:
        ref_name = "OwnJobRequest"


class OwnRequestPageSerializer(serializers.Serializer):
    """Only used to describe the paginated answer in the API docs."""

    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = OwnRequestOutputSerializer(many=True)

    class Meta:
        ref_name = "OwnJobRequestPage"


class CreateRequestApi(APIView):
    """POST requests: a client publishes a job request (FP2)."""

    permission_classes = [IsClient]
    # multipart/form-data is needed to upload photos; JSON works when there are no photos
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    class InputSerializer(serializers.Serializer):
        trade_id = serializers.IntegerField(min_value=1)
        description = serializers.CharField(max_length=2000)
        latitude = serializers.DecimalField(
            max_digits=9, decimal_places=6, min_value=-90, max_value=90
        )
        longitude = serializers.DecimalField(
            max_digits=9, decimal_places=6, min_value=-180, max_value=180
        )
        general_area = serializers.CharField(max_length=120)
        photos = serializers.ListField(
            child=serializers.ImageField(validators=[validate_photo]),
            required=False,
            default=list,
        )

        class Meta:
            ref_name = "CreateJobRequestInput"

    @extend_schema(
        request={"multipart/form-data": InputSerializer, "application/json": InputSerializer},
        responses={201: OwnRequestOutputSerializer},
    )
    def post(self, request):
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)  # bad input -> 400 automatically
        job_request = services.create_request(
            client_user_id=request.user.id, **serializer.validated_data
        )
        return Response(
            OwnRequestOutputSerializer(job_request).data, status=status.HTTP_201_CREATED
        )


class MyRequestListApi(APIView):
    """GET requests/mine: the client's own requests, newest first, paginated (FP2)."""

    permission_classes = [IsClient]

    @extend_schema(
        parameters=[
            OpenApiParameter("limit", int, description="How many requests (default 20, max 100)"),
            OpenApiParameter("offset", int, description="How many requests to skip"),
        ],
        responses={200: OwnRequestPageSerializer},
    )
    def get(self, request):
        requests_ = selectors.list_requests_for_client(client_user_id=request.user.id)
        return paginated_response(
            request=request,
            view=self,
            queryset=requests_,
            serializer_class=OwnRequestOutputSerializer,
        )


class ConfirmedWorkerSerializer(serializers.Serializer):
    worker_user_id = serializers.IntegerField()
    full_name = serializers.CharField()
    phone = serializers.CharField(allow_null=True)

    class Meta:
        ref_name = "ConfirmedWorker"


class OwnerRequestDetailSerializer(serializers.Serializer):
    """GET requests/{id} for the client who created it: everything."""

    view = serializers.CharField(help_text='"owner"')
    id = serializers.IntegerField(source="request.id")
    trade_id = serializers.IntegerField(source="request.trade_id")
    description = serializers.CharField(source="request.description")
    latitude = serializers.DecimalField(source="request.latitude", max_digits=9, decimal_places=6)
    longitude = serializers.DecimalField(source="request.longitude", max_digits=9, decimal_places=6)
    general_area = serializers.CharField(source="request.general_area")
    status = serializers.CharField(
        source="request.status", help_text="open, worker_confirmed or completed"
    )
    moderation_status = serializers.CharField(
        source="request.moderation_status", help_text="pending, approved or rejected"
    )
    rejection_reason = serializers.CharField(source="request.rejection_reason", allow_blank=True)
    reviewed_at = serializers.DateTimeField(source="request.reviewed_at", allow_null=True)
    photos = RequestPhotoOutputSerializer(source="request.photos", many=True)
    confirmed_worker = ConfirmedWorkerSerializer(allow_null=True)
    created_at = serializers.DateTimeField(source="request.created_at")
    updated_at = serializers.DateTimeField(source="request.updated_at")
    confirmed_at = serializers.DateTimeField(source="request.confirmed_at", allow_null=True)
    completed_at = serializers.DateTimeField(source="request.completed_at", allow_null=True)

    class Meta:
        ref_name = "OwnerJobRequestDetail"


class MyApplicationShortSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    status = serializers.CharField(help_text="applied, confirmed or not_selected")

    class Meta:
        ref_name = "MyApplicationShort"


class WorkerRequestDetailSerializer(serializers.Serializer):
    """GET requests/{id} for a worker: the general area only, never the exact location (FC2)."""

    view = serializers.CharField(help_text='"worker"')
    id = serializers.IntegerField(source="request.id")
    trade_id = serializers.IntegerField(source="request.trade_id")
    description = serializers.CharField(source="request.description")
    general_area = serializers.CharField(source="request.general_area")
    status = serializers.CharField(
        source="request.status", help_text="open, worker_confirmed or completed"
    )
    photos = serializers.SerializerMethodField()
    my_application = MyApplicationShortSerializer(
        allow_null=True, help_text="null if this worker has not applied"
    )
    created_at = serializers.DateTimeField(source="request.created_at")

    class Meta:
        ref_name = "WorkerJobRequestDetail"

    @extend_schema_field(RequestPhotoOutputSerializer(many=True))
    def get_photos(self, detail):
        if not detail.show_photos:
            return []  # photos are only shared with workers while the request is open
        return RequestPhotoOutputSerializer(detail.request.photos.all(), many=True).data


class RequestDetailApi(APIView):
    """GET requests/{request_id}: the owner sees everything, a worker sees the general area.
    PATCH requests/{request_id}: the owner edits a pending or rejected request (moderation).
    DELETE requests/{request_id}: the owner deletes it while nobody has applied (M3.8)."""

    # GET: any logged-in user, who may see what is decided in services.get_request_detail.
    # PATCH and DELETE: clients only; the service checks that it is their request.
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_permissions(self):
        if self.request.method in ("PATCH", "DELETE"):
            return [IsClient()]
        return [IsAuthenticated()]

    class UpdateInputSerializer(CreateRequestApi.InputSerializer):
        keep_photo_ids = serializers.ListField(
            child=serializers.IntegerField(min_value=1),
            required=False,
            default=list,
            help_text="The existing photos to keep; the others are removed.",
        )

        class Meta:
            ref_name = "UpdateJobRequestInput"

    @extend_schema(
        responses={
            200: PolymorphicProxySerializer(
                component_name="JobRequestDetail",
                serializers=[OwnerRequestDetailSerializer, WorkerRequestDetailSerializer],
                resource_type_field_name=None,
            )
        }
    )
    def get(self, request, request_id: int):
        roles = list(request.auth.get("roles", [])) if request.auth else []
        detail = services.get_request_detail(
            request_id=request_id, user_id=request.user.id, roles=roles
        )
        if detail.view == services.OWNER_VIEW:
            return Response(OwnerRequestDetailSerializer(detail).data)
        return Response(WorkerRequestDetailSerializer(detail).data)

    @extend_schema(
        request={
            "multipart/form-data": UpdateInputSerializer,
            "application/json": UpdateInputSerializer,
        },
        responses={200: OwnerRequestDetailSerializer},
    )
    def patch(self, request, request_id: int):
        serializer = self.UpdateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.update_request(
            request_id=request_id, client_user_id=request.user.id, **serializer.validated_data
        )
        detail = services.get_request_detail(
            request_id=request_id, user_id=request.user.id, roles=["client"]
        )
        return Response(OwnerRequestDetailSerializer(detail).data)

    @extend_schema(
        responses={204: None},
        description=(
            "Delete your own request and its photos while nobody has applied to it (M3.8). "
            "409 when a worker applied, 404 for a request that is not yours."
        ),
    )
    def delete(self, request, request_id: int):
        services.delete_request(request_id=request_id, client_user_id=request.user.id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ApplyApi(APIView):
    """POST requests/{request_id}/apply: a worker applies to an open request (FP7)."""

    permission_classes = [IsWorker]

    class OutputSerializer(serializers.Serializer):
        id = serializers.IntegerField()
        request_id = serializers.IntegerField()
        status = serializers.ChoiceField(choices=Application.Status.choices)
        created_at = serializers.DateTimeField()

        class Meta:
            ref_name = "Application"

    @extend_schema(request=None, responses={201: OutputSerializer})
    def post(self, request, request_id: int):
        # No try/except: NotFound, Conflict and Forbidden become 404, 409 and 403 automatically
        # (common/exception_handler.py).
        application = services.apply_to_request(
            request_id=request_id, worker_user_id=request.user.id
        )
        return Response(self.OutputSerializer(application).data, status=status.HTTP_201_CREATED)


class MyApplicationOutputSerializer(serializers.Serializer):
    """One of the worker's applications, with a short view of the request (general area only)."""

    id = serializers.IntegerField()
    status = serializers.CharField(help_text="applied, confirmed or not_selected")
    created_at = serializers.DateTimeField()
    request_id = serializers.IntegerField()
    request_trade_id = serializers.IntegerField(source="request.trade_id")
    request_description = serializers.CharField(source="request.description")
    request_general_area = serializers.CharField(source="request.general_area")
    request_status = serializers.CharField(
        source="request.status", help_text="open, worker_confirmed or completed"
    )
    # no exact location of the request here (FC2)

    class Meta:
        ref_name = "MyApplication"


class MyApplicationPageSerializer(serializers.Serializer):
    """Only used to describe the paginated answer in the API docs."""

    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = MyApplicationOutputSerializer(many=True)

    class Meta:
        ref_name = "MyApplicationPage"


class MyApplicationListApi(APIView):
    """GET applications/mine: the worker's own applications with their status (FP7)."""

    permission_classes = [IsWorker]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "limit", int, description="How many applications (default 20, max 100)"
            ),
            OpenApiParameter("offset", int, description="How many applications to skip"),
        ],
        responses={200: MyApplicationPageSerializer},
    )
    def get(self, request):
        applications = selectors.list_applications_for_worker(worker_user_id=request.user.id)
        return paginated_response(
            request=request,
            view=self,
            queryset=applications,
            serializer_class=MyApplicationOutputSerializer,
        )


class NearbyRequestOutputSerializer(serializers.Serializer):
    """A request as a worker sees it: the general area only, never the exact location (FC2)."""

    id = serializers.IntegerField()
    trade_id = serializers.IntegerField()
    description = serializers.CharField()
    general_area = serializers.CharField()
    status = serializers.CharField()  # always "open" in this list
    created_at = serializers.DateTimeField()
    # no latitude / longitude here, on purpose

    class Meta:
        ref_name = "NearbyJobRequest"


class NearbyRequestPageSerializer(serializers.Serializer):
    """Only used to describe the paginated answer in the API docs."""

    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = NearbyRequestOutputSerializer(many=True)

    class Meta:
        ref_name = "NearbyJobRequestPage"


class NearbyRequestListApi(APIView):
    """GET requests/nearby: open requests of the worker's trades in their radius (FP6)."""

    permission_classes = [IsWorker]

    class FilterSerializer(serializers.Serializer):
        radius_km = serializers.IntegerField(required=False, min_value=1)

        class Meta:
            ref_name = "NearbyRequestFilter"

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "radius_km", int, description="Search radius in km (default: the profile's)"
            ),
            OpenApiParameter("limit", int, description="How many requests (default 20, max 100)"),
            OpenApiParameter("offset", int, description="How many requests to skip"),
        ],
        responses={200: NearbyRequestPageSerializer},
    )
    def get(self, request):
        filters = self.FilterSerializer(data=request.query_params)
        filters.is_valid(raise_exception=True)  # radius_km=0 or "abc" -> 400
        requests_ = services.list_nearby_requests_for_worker(
            worker_user_id=request.user.id, **filters.validated_data
        )
        # The list is complete and already sorted, so page 2 continues where page 1 stopped.
        return paginated_response(
            request=request,
            view=self,
            queryset=requests_,
            serializer_class=NearbyRequestOutputSerializer,
        )


class ApplicantPhotoSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    image = serializers.CharField(source="image_url")  # the URL of the photo

    class Meta:
        ref_name = "ApplicantPortfolioPhoto"


class ApplicantPostSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    title = serializers.CharField()
    description = serializers.CharField()
    photos = ApplicantPhotoSerializer(many=True)

    class Meta:
        ref_name = "ApplicantPortfolioPost"


class ApplicantOutputSerializer(serializers.Serializer):
    application_id = serializers.IntegerField()
    status = serializers.CharField()  # applied, confirmed or not_selected
    applied_at = serializers.DateTimeField()
    worker_user_id = serializers.IntegerField()
    full_name = serializers.CharField()
    phone = serializers.CharField(allow_null=True)
    bio = serializers.CharField(allow_blank=True)
    trades = serializers.ListField(child=serializers.CharField())
    portfolio = ApplicantPostSerializer(many=True)  # approved posts only
    score = serializers.FloatField(
        allow_null=True, help_text="average rating from 1 to 5; null while review_count is 0"
    )
    review_count = serializers.IntegerField(help_text="number of reviews of the worker")

    class Meta:
        ref_name = "Applicant"


class ApplicantPageSerializer(serializers.Serializer):
    """Only used to describe the paginated answer in the API docs."""

    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = ApplicantOutputSerializer(many=True)

    class Meta:
        ref_name = "ApplicantPage"


class ApplicantListApi(APIView):
    """GET requests/{request_id}/applications: applicants of the client's own request (FP8)."""

    permission_classes = [IsClient]

    @extend_schema(
        parameters=[
            OpenApiParameter("limit", int, description="How many applicants (default 20, max 100)"),
            OpenApiParameter("offset", int, description="How many applicants to skip"),
        ],
        responses={200: ApplicantPageSerializer},
    )
    def get(self, request, request_id: int):
        # NotFound and Forbidden become 404 and 403 automatically (common/exception_handler.py)
        applicants = services.list_applicants(request_id=request_id, client_user_id=request.user.id)
        return paginated_response(
            request=request,
            view=self,
            queryset=applicants,
            serializer_class=ApplicantOutputSerializer,
        )


class ConfirmWorkerApi(APIView):
    """POST requests/{request_id}/confirm/{application_id}: the owner chooses a worker (FP9)."""

    permission_classes = [IsClient]

    class OutputSerializer(serializers.Serializer):
        application_id = serializers.IntegerField(source="id")
        application_status = serializers.CharField(source="status", help_text='"confirmed"')
        worker_user_id = serializers.IntegerField()
        request_id = serializers.IntegerField()
        request_status = serializers.CharField(
            source="request.status", help_text='"worker_confirmed"'
        )
        confirmed_at = serializers.DateTimeField(source="request.confirmed_at")

        class Meta:
            ref_name = "ConfirmWorkerResult"

    @extend_schema(request=None, responses={200: OutputSerializer})
    def post(self, request, request_id: int, application_id: int):
        # NotFound, Forbidden and Conflict become 404, 403 and 409 (common/exception_handler.py)
        application = services.confirm_worker(
            request_id=request_id, application_id=application_id, client_user_id=request.user.id
        )
        return Response(self.OutputSerializer(application).data)


class CompleteRequestApi(APIView):
    """POST requests/{request_id}/complete: the owner marks the job as done (FP10)."""

    permission_classes = [IsClient]

    class OutputSerializer(serializers.Serializer):
        id = serializers.IntegerField()
        status = serializers.CharField(help_text='"completed"')
        confirmed_at = serializers.DateTimeField()
        completed_at = serializers.DateTimeField()

        class Meta:
            ref_name = "CompleteRequestResult"

    @extend_schema(request=None, responses={200: OutputSerializer})
    def post(self, request, request_id: int):
        # NotFound, Forbidden and Conflict become 404, 403 and 409 (common/exception_handler.py)
        job_request = services.complete_request(
            request_id=request_id, client_user_id=request.user.id
        )
        return Response(self.OutputSerializer(job_request).data)


class RequestPhotoFileApi(APIView):
    """GET photos/request/{token}: the file of one request photo (A3.2).

    The token is a signed link that the API gave only to the owner client, to the workers of
    the request's trade while the approved request is open, and to the staff who review it.
    A forged, changed or expired token gives 404."""

    authentication_classes: list = []  # the link itself is the proof; an <img> sends no JWT
    permission_classes = [AllowAny]

    @extend_schema(exclude=True)
    def get(self, request, token):
        photo_id = photo_id_from_token("request", token)
        photo = selectors.get_request_photo(photo_id=photo_id) if photo_id else None
        if photo is None:
            raise NotFound("Photo not found.")
        return photo_response(photo.image)


# ---------------------------------------------------------------------------------------------
# Request moderation: staff screens. Staff never get the exact location, the client or a phone
# number (FC2): only what they need to judge the request.
# ---------------------------------------------------------------------------------------------


class StaffRequestOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    trade_id = serializers.IntegerField()
    description = serializers.CharField()
    general_area = serializers.CharField()
    photos = RequestPhotoOutputSerializer(many=True)
    moderation_status = serializers.ChoiceField(choices=JobRequest.ModerationStatus.choices)
    rejection_reason = serializers.CharField(allow_blank=True)
    reviewed_at = serializers.DateTimeField(allow_null=True)
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()

    class Meta:
        ref_name = "StaffJobRequest"


class StaffRequestListApi(APIView):
    """GET staff/requests?status=pending|approved|rejected (default pending)."""

    permission_classes = [IsStaff]

    class QuerySerializer(serializers.Serializer):
        status = serializers.ChoiceField(
            choices=JobRequest.ModerationStatus.choices,
            required=False,
            default=JobRequest.ModerationStatus.PENDING,
        )

        class Meta:
            ref_name = "StaffRequestQuery"

    @extend_schema(
        parameters=[
            OpenApiParameter("status", str, enum=JobRequest.ModerationStatus.values, required=False)
        ],
        responses={200: StaffRequestOutputSerializer(many=True)},
    )
    def get(self, request):
        query = self.QuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        requests_ = services.list_requests_for_staff(status=query.validated_data["status"])
        return Response(StaffRequestOutputSerializer(requests_, many=True).data)


class ApproveRequestApi(APIView):
    """POST staff/requests/{request_id}/approve: workers of the trade nearby can now see it."""

    permission_classes = [IsStaff]

    @extend_schema(request=None, responses={200: StaffRequestOutputSerializer})
    def post(self, request, request_id: int):
        job_request = services.approve_request(
            request_id=request_id, staff_user_id=request.user.id, roles=token_roles(request)
        )
        return Response(StaffRequestOutputSerializer(job_request).data)


class RejectRequestApi(APIView):
    """POST staff/requests/{request_id}/reject: back to the client with a reason."""

    permission_classes = [IsStaff]

    class InputSerializer(serializers.Serializer):
        rejection_reason = serializers.CharField(allow_blank=False, trim_whitespace=True)

        class Meta:
            ref_name = "RejectJobRequestInput"

    @extend_schema(request=InputSerializer, responses={200: StaffRequestOutputSerializer})
    def post(self, request, request_id: int):
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        job_request = services.reject_request(
            request_id=request_id,
            staff_user_id=request.user.id,
            roles=token_roles(request),
            **serializer.validated_data,
        )
        return Response(StaffRequestOutputSerializer(job_request).data)
