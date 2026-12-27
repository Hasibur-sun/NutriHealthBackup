from datetime import date

from django import forms

from ..models import User

# Checks that more than one forms file uses. Ask the team before changing them.


# Return the email in small letters. The same email cannot be used twice.
# A user who edits the profile may keep the old email, so own_id is skipped.
def check_new_email(email, own_id=None):
    email = email.lower()
    if User.objects.filter(email__iexact=email).exclude(id=own_id).exists():
        raise forms.ValidationError("An account with this email already exists.")
    return email


# A date of birth cannot be in the future or before 1900.
def check_date_of_birth(date_of_birth):
    if date_of_birth and date_of_birth.year < 1900:
        raise forms.ValidationError("Enter a date of birth from 1900 or later.")
    if date_of_birth and date_of_birth > date.today():
        raise forms.ValidationError("Date of birth cannot be in the future.")
    return date_of_birth


# Return True if the first bytes of the file belong to a PNG, JPEG or WebP picture.
def is_picture(file):
    start = file.read(12)
    file.seek(0)
    is_webp = start[:4] == b"RIFF" and start[8:] == b"WEBP"
    return start.startswith(b"\x89PNG") or start.startswith(b"\xff\xd8\xff") or is_webp


# Return True if the file is a PDF document. A PDF always starts with "%PDF-".
def is_pdf(file):
    start = file.read(5)
    file.seek(0)
    return start == b"%PDF-"


# Do not allow a file that is bigger than this many megabytes.
def check_size(file, megabytes):
    if file.size > megabytes * 1024 * 1024:
        raise forms.ValidationError(f"The file cannot be bigger than {megabytes} MB.")


# A photo must be a real picture and not too big.
def check_photo(photo):
    check_size(photo, 5)
    if not is_picture(photo):
        raise forms.ValidationError("The photo must be a PNG, JPEG or WebP picture.")
    return photo
