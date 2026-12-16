from django.contrib import admin
from .models import Profile, FoodPreferences


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    # Phone numbers are private to their owner and permitted mutual matches
    exclude = ["phone_number", "share_phone_number"]


admin.site.register(FoodPreferences)

# Register your models here.
