# Makes the services folder a package: the business logic (use cases). Each service is one class for one area.
# Rules: services get their dependencies in the constructor, never write SQL, never read HTTP requests, and raise AppError for user messages.

# (Without this file, `from ..services.batch_service import ...` from other folders would not find the modules.)
