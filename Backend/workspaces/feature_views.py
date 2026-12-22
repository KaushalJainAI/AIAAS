"""`/api/workspaces/features/`: plan, approve, build, pull request.

Thin: owner check, validation and status codes. The rules are in `features.py`.
"""
from __future__ import annotations

from adrf.decorators import api_view as async_api_view
from asgiref.sync import sync_to_async
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.decorators import permission_classes, throttle_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle

from core.http.throttling import CodeRunThrottle

from . import features
from .feature_serializers import (
    ApprovePlanSerializer,
    CodeFeatureCreateSerializer,
    CodeFeatureDetailSerializer,
    CodeFeatureDiffSerializer,
    CodeFeatureListSerializer,
    ReplanSerializer,
)
from .serializers import WorkspaceErrorSerializer

_ERRORS = {code: WorkspaceErrorSerializer for code in (400, 402, 404, 409, 502, 503)}
_PAID = [AnonRateThrottle, UserRateThrottle, CodeRunThrottle]


def _failure(error: features.FeatureError) -> Response:
    body = {'error': str(error)}
    if error.detail:
        body['detail'] = error.detail
    return Response(body, status=error.status)


def _invalid(errors) -> Response:
    """The first validation problem, in the routes' `{error}` shape."""
    field, value = next(iter(errors.items()))
    while isinstance(value, dict):
        field, value = next(iter(value.items()))
    return Response({'error': f'{field}: {value[0]}'}, status=400)


async def _owned(request, pk: int):
    feature = await sync_to_async(features.find)(request.user, pk)
    if feature is None:
        raise features.FeatureError('Not found.', 404)
    return feature


async def _detail(feature, status: int = 200) -> Response:
    data = await features.detail(feature.pk)
    return Response(CodeFeatureDetailSerializer(data).data, status=status)


@extend_schema(
    methods=['GET'],
    parameters=[OpenApiParameter('project', int, required=False)],
    responses={200: CodeFeatureListSerializer, 404: WorkspaceErrorSerializer},
)
@extend_schema(
    methods=['POST'], request=CodeFeatureCreateSerializer,
    responses={201: CodeFeatureDetailSerializer, **_ERRORS},
)
@async_api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
@throttle_classes(_PAID)
async def feature_collection(request):
    """List the caller's features, or ask for a new one (starts a planning run)."""
    try:
        if request.method == 'GET':
            project = request.query_params.get('project')
            if project is not None and not project.isdigit():
                return Response({'error': 'project: A valid integer is required.'}, status=400)
            data = await sync_to_async(features.listing)(
                request.user, int(project) if project is not None else None)
            return Response(CodeFeatureListSerializer(data).data)
        body = CodeFeatureCreateSerializer(data=request.data)
        if not await sync_to_async(body.is_valid)():
            return _invalid(body.errors)
        value = body.validated_data
        feature = await features.create(
            request.user, value['project'], value.get('title', ''), value['intent'])
        return await _detail(feature, status=201)
    except features.FeatureError as error:
        return _failure(error)


@extend_schema(responses={200: CodeFeatureDetailSerializer, 404: WorkspaceErrorSerializer})
@async_api_view(['GET'])
@permission_classes([IsAuthenticated])
async def feature_detail(request, pk: int):
    """One feature; reading it also settles a finished run."""
    try:
        return await _detail(await _owned(request, pk))
    except features.FeatureError as error:
        return _failure(error)


@extend_schema(responses={200: CodeFeatureDiffSerializer, 413: WorkspaceErrorSerializer, **_ERRORS})
@async_api_view(['GET'])
@permission_classes([IsAuthenticated])
async def feature_diff(request, pk: int):
    """What the branch changes against its base."""
    try:
        data = await features.diff(await _owned(request, pk))
        return Response(CodeFeatureDiffSerializer(data).data)
    except features.FeatureError as error:
        return _failure(error)


def _action(name: str, *, body=None, paid: bool = False):
    """One POST that changes a feature and answers with its new detail."""
    async def view(request, pk: int):
        try:
            feature = await _owned(request, pk)
            args = []
            if body is not None:
                serializer = body(data=request.data)
                if not await sync_to_async(serializer.is_valid)():
                    return _invalid(serializer.errors)
                args = [serializer.validated_data.get(
                    'commands' if body is ApprovePlanSerializer else 'note')]
            await getattr(features, name)(feature, *args)
            return await _detail(feature)
        except features.FeatureError as error:
            return _failure(error)

    view.__name__ = f'feature_{name}'
    view.__doc__ = getattr(features, name).__doc__
    wrapped = permission_classes([IsAuthenticated])(view)
    if paid:
        wrapped = throttle_classes(_PAID)(wrapped)
    return extend_schema(
        operation_id=f'workspaces_features_{name}', request=body,
        responses={200: CodeFeatureDetailSerializer, **_ERRORS},
    )(async_api_view(['POST'])(wrapped))


approve_plan = _action('approve_plan', body=ApprovePlanSerializer, paid=True)
replan = _action('replan', body=ReplanSerializer, paid=True)
open_pr = _action('open_pull_request')
cancel = _action('cancel')
retry = _action('retry', paid=True)
