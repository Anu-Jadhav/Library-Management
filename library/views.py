# API code
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from .serializers import *
from django.contrib.auth import authenticate
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework.permissions import IsAuthenticated
from .models import *
import csv
from django.http import HttpResponse

def get_tokens_for_user(user):
    refresh = RefreshToken.for_user(user)
    return {
        'refresh': str(refresh),
        'access': str(refresh.access_token),
    }

class RegisterApiView(APIView):
    def post(self,request,format=None):
        serializer=MyUserserializrs(data=request.data)
        if serializer.is_valid(raise_exception=True):
            user=serializer.save()
            return Response({"msg":"registetion successfull"},status=status.HTTP_201_CREATED)
        return Response(serializer.errors,status=status.HTTP_400_BAD_REQUEST)
from django.db.models import Count

class LoginApiView(APIView):
    def post(self, request, format=None):
        serializer = MyUserLoginserializrs(data=request.data)
        if serializer.is_valid(raise_exception=True):
            email = serializer.validated_data.get("email")
            password = serializer.validated_data.get("password")
            user = authenticate(email=email, password=password)
            if user is not None:
                if user.is_librarian:
                    books = Book.objects.all()
                else:
                    books = Book.objects.filter(is_available=True)
                serialized_books = allbookShow(books, many=True)
                token = get_tokens_for_user(user)
                return Response({"Token": token, "book_list": serialized_books.data}, status=status.HTTP_200_OK)
            else:
                return Response(
                    {'errors': {'non_field_errors': ['Email and password not found.']}},
                    status=status.HTTP_404_NOT_FOUND
                )

from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError


class BooksAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        user = request.user
        if user.is_librarian:
            books = Book.objects.all()
        else:
            books = Book.objects.filter(is_available=True)
        serializer = allbookShow(books, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)
       
class BookCreateAPIView(APIView):
    permission_classes=[IsAuthenticated]
    def post(self, request):
        if not request.user.is_librarian:
            return Response({"error": "You are not authorized to add books."} ,status=status.HTTP_403_FORBIDDEN)
        serializer=BookSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class ProfileApiView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request, format=None):
        serializer = ProfileSerializer(request.user)
        return Response(serializer.data, status=status.HTTP_200_OK)


class PasschangeApi(APIView):
    permission_classes=[IsAuthenticated]
    def post(self, request, format=None):
        serializer = ChangePasswordSerializers(data=request.data, context={'user': request.user})
        if serializer.is_valid(raise_exception=True):
            return Response({"msg": "Password change successful"}, status=status.HTTP_200_OK)
        return Response({'errors': {'non_field_errors': ['Password not found']}}, status=status.HTTP_404_NOT_FOUND)

class BorrowRequestCreateAPIView(APIView):
    permission_classes=[IsAuthenticated]
    def post(self, request):
        user = request.user
        if user.is_librarian:
            return Response({"error": "Librarians cannot create borrow requests."}, status=status.HTTP_403_FORBIDDEN)

        serializer = BorrowRequestSerializer(data=request.data, context={'request': request})
        
        if serializer.is_valid():
            borrow_request = serializer.save(user=user)
            return Response({
                "message": "Borrow request created successfully.",
                "request_id": borrow_request.id
            }, status=status.HTTP_201_CREATED)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        

class BorrowRequestApprovalAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def patch(self, request, pk):
        if not request.user.is_librarian:
            return Response({"error": "You are not authorized to approve or deny borrow requests."},status=status.HTTP_403_FORBIDDEN,)
        try:
            borrow_request = BorrowRequest.objects.get(id=pk)
        except BorrowRequest.DoesNotExist:
            return Response({"error": f"Borrow request with ID {pk} not found."},status=status.HTTP_404_NOT_FOUND,)

        if borrow_request.status not in [BorrowRequest.PENDING, BorrowRequest.APPROVED]:
            return Response({"error": "Only pending or approved requests can be updated."},status=status.HTTP_400_BAD_REQUEST)

        serializer = BorrowRequestStatusUpdateSerializer(borrow_request, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response({"message": "Borrow request updated successfully.", "data": serializer.data}, status=status.HTTP_200_OK)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)