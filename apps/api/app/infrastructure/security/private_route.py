"""No-store headers for private HTTP results and handled route errors."""
from inspect import isawaitable
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from starlette.exceptions import HTTPException


class PrivateRoute(APIRoute):
    def get_route_handler(self):
        handler=super().get_route_handler()
        async def private_handler(request):
            try:
                response=await handler(request)
            except HTTPException as error:
                error.headers={**(error.headers or {}),'Cache-Control':'no-store'}
                raise
            except RequestValidationError as error:
                render=request.app.exception_handlers.get(RequestValidationError,request_validation_exception_handler)
                response=render(request,error)
                if isawaitable(response):response=await response
            response.headers['Cache-Control']='no-store'
            return response
        return private_handler
