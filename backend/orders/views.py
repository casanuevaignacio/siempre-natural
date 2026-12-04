from rest_framework import generics, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework.throttling import ScopedRateThrottle

from catalog.google_sheets import sync_catalog_from_google_sheet
from .notifications import send_order_notification
from .serializers import (
    OrderCreateSerializer,
    OrderCreatedSerializer,
    WholesaleOrderCreateSerializer,
)


@method_decorator(csrf_protect, name="dispatch")
class OrderCreateView(generics.CreateAPIView):
    serializer_class = OrderCreateSerializer
    permission_classes = [AllowAny]

    def get_serializer_class(self):
        if self.request.method == "POST":
            return OrderCreateSerializer
        return OrderCreatedSerializer

    def create(self, request, *args, **kwargs):
        sync_catalog_from_google_sheet()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = serializer.save()
        email_notification_sent = send_order_notification(order)
        response_data = dict(OrderCreatedSerializer(order).data)
        response_data["email_notification_sent"] = email_notification_sent
        return Response(
            response_data,
            status=status.HTTP_201_CREATED,
        )


@method_decorator(csrf_protect, name="dispatch")
class WholesaleOrderCreateView(generics.CreateAPIView):
    serializer_class = WholesaleOrderCreateSerializer
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "wholesale_order"

    def create(self, request, *args, **kwargs):
        sync_catalog_from_google_sheet()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = serializer.save()
        email_notification_sent = send_order_notification(order)
        response_data = dict(OrderCreatedSerializer(order).data)
        response_data["email_notification_sent"] = email_notification_sent
        return Response(
            response_data,
            status=status.HTTP_201_CREATED,
        )
