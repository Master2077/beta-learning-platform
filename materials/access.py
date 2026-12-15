from users.permissions import IsModerator


def visible_to(queryset, request):
    if not request.user.is_authenticated:
        return queryset.none()
    if IsModerator().has_permission(request, None):
        return queryset
    return queryset.filter(owner=request.user)
