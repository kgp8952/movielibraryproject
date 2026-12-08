from django import template

register = template.Library()


@register.filter
def localized_title(movie, language="en"):
    return movie.get_display_title(language)