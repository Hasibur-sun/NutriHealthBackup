from django import forms
from django.core.validators import FileExtensionValidator

from ..models import Message
from ..shared.common_forms import check_size, is_pdf, is_picture

# Form of the message pages.


# Checks one message. The category is only used for recommendations.
class MessageForm(forms.ModelForm):
    text = forms.CharField()
    file = forms.FileField(
        required=False,
        validators=[FileExtensionValidator(["pdf", "png", "jpg", "jpeg", "webp"])],
    )

    class Meta:
        model = Message
        fields = ["text", "category", "file"]

    # Browsers send a new line as two characters, so make it one before counting.
    def clean_text(self):
        text = self.cleaned_data["text"].replace("\r\n", "\n")
        if len(text) > 2000:
            raise forms.ValidationError("The message cannot be longer than 2000 characters.")
        return text

    # The file can be empty. Otherwise it must be a real PDF or picture and not too big.
    def clean_file(self):
        file = self.cleaned_data["file"]
        if file:
            check_size(file, 5)
            if not (is_pdf(file) or is_picture(file)):
                raise forms.ValidationError("The file must be a PDF, PNG, JPEG or WebP file.")
        return file
