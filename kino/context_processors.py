from library.models import UserSettings


def user_preferences(request):
    interface_language = "en"
    if request.user.is_authenticated:
        interface_language = UserSettings.objects.filter(user=request.user).values_list(
            "interface_language", flat=True
        ).first() or interface_language
    return {"interface_language": interface_language}