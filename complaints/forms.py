"""Forms used to create complaints, update them and leave feedback."""

from django import forms
from django.conf import settings

from .models import Category, Complaint, Feedback

CONTROL = {"class": "form-control"}
SELECT = {"class": "form-select"}


class ComplaintForm(forms.ModelForm):
    """
    The student's complaint submission form.

    Note what is NOT here: status, priority, assigned_to. A student must not be
    able to set those, so they are simply absent from the form. Leaving a field
    out of `fields` is the safest way to make it un-settable - much safer than
    hiding it with CSS, which a user can undo.
    """

    class Meta:
        model = Complaint
        fields = ["category", "title", "description", "location", "image"]
        widgets = {
            "category": forms.Select(attrs=SELECT),
            "title": forms.TextInput(attrs={
                **CONTROL,
                "placeholder": "Short summary, e.g. Ceiling fan not working in B-204",
                "maxlength": 150,
            }),
            "description": forms.Textarea(attrs={
                **CONTROL, "rows": 5,
                "placeholder": "Describe the problem: what is wrong, since when, "
                               "and anything that helps the staff find it.",
            }),
            "location": forms.TextInput(attrs={
                **CONTROL,
                "placeholder": "Building / block / room, e.g. Hostel B, Room 204",
            }),
            "image": forms.ClearableFileInput(attrs={
                "class": "form-control", "accept": "image/*",
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Retired categories must not appear in the dropdown, but complaints
        # already filed under them stay valid.
        self.fields["category"].queryset = Category.objects.filter(
            is_active=True
        ).select_related("department")
        self.fields["category"].empty_label = "-- Select a category --"
        self.fields["image"].required = False

    def clean_title(self):
        title = self.cleaned_data["title"].strip()
        if len(title) < 8:
            raise forms.ValidationError(
                "Please write a slightly longer title (at least 8 characters)."
            )
        return title

    def clean_description(self):
        description = self.cleaned_data["description"].strip()
        if len(description) < 20:
            raise forms.ValidationError(
                "Please describe the problem in at least 20 characters so the "
                "staff know what to look for."
            )
        return description

    def clean_location(self):
        location = self.cleaned_data["location"].strip()
        if len(location) < 3:
            raise forms.ValidationError("Please give a more specific location.")
        return location

    def clean_image(self):
        """
        Validate the upload on the server.

        The `accept="image/*"` attribute on the input only filters the file
        picker - it stops nothing. This check is the real one.
        """
        image = self.cleaned_data.get("image")
        if not image:
            return image
        max_size = getattr(settings, "MAX_UPLOAD_SIZE", 5 * 1024 * 1024)
        if image.size > max_size:
            raise forms.ValidationError(
                f"Image is too large ({image.size / 1024 / 1024:.1f} MB). "
                f"Maximum allowed is {max_size / 1024 / 1024:.0f} MB."
            )
        content_type = getattr(image, "content_type", "")
        if content_type and not content_type.startswith("image/"):
            raise forms.ValidationError("Only image files can be attached.")
        return image


class StaffUpdateForm(forms.Form):
    """
    The form a staff member uses to move a complaint along.

    This is a plain Form, not a ModelForm, because the action is not "edit these
    fields" but "perform this transition" - the actual saving is done by
    services.change_status() so the audit log is always written.
    """

    STAFF_CHOICES = [
        (Complaint.Status.IN_PROGRESS, "Start working (In Progress)"),
        (Complaint.Status.RESOLVED, "Mark as Resolved"),
        (Complaint.Status.REJECTED, "Reject"),
    ]

    new_status = forms.ChoiceField(
        choices=STAFF_CHOICES,
        widget=forms.Select(attrs=SELECT),
        label="Update status to",
    )
    note = forms.CharField(
        widget=forms.Textarea(attrs={
            **CONTROL, "rows": 3,
            "placeholder": "What did you do / what is the current situation?",
        }),
        required=False,
        label="Note",
    )

    def __init__(self, *args, complaint=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.complaint = complaint
        if complaint is not None:
            # Only offer transitions that are actually legal right now, so the
            # staff member cannot pick an option that will be rejected.
            self.fields["new_status"].choices = [
                (value, label)
                for value, label in self.STAFF_CHOICES
                if complaint.can_transition_to(value)
            ]

    def clean(self):
        cleaned = super().clean()
        status = cleaned.get("new_status")
        note = (cleaned.get("note") or "").strip()
        # Resolving or rejecting a complaint without saying why destroys the
        # value of the audit log, so we insist on a note for those two.
        if status in (Complaint.Status.RESOLVED, Complaint.Status.REJECTED) and len(note) < 10:
            self.add_error(
                "note",
                "Please write at least 10 characters explaining the outcome.",
            )
        cleaned["note"] = note
        return cleaned


class FeedbackForm(forms.ModelForm):
    """Student's rating once a complaint has been resolved."""

    RATING_CHOICES = [
        (5, "5 - Excellent"),
        (4, "4 - Good"),
        (3, "3 - Acceptable"),
        (2, "2 - Poor"),
        (1, "1 - Very poor"),
    ]

    rating = forms.TypedChoiceField(
        choices=RATING_CHOICES,
        coerce=int,
        widget=forms.RadioSelect(attrs={"class": "form-check-input"}),
        label="How satisfied are you with the resolution?",
    )

    class Meta:
        model = Feedback
        fields = ["rating", "comment"]
        widgets = {
            "comment": forms.Textarea(attrs={
                **CONTROL, "rows": 3,
                "placeholder": "Optional: anything you would like to add.",
            }),
        }


class ComplaintFilterForm(forms.Form):
    """
    Filter bar shown above the complaint lists.

    Every field is optional; a blank field simply means 'do not filter on this'.
    """

    q = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={
            **CONTROL, "placeholder": "Search reference, title or location...",
        }),
    )
    status = forms.ChoiceField(
        required=False,
        choices=[("", "All statuses")] + list(Complaint.Status.choices),
        widget=forms.Select(attrs=SELECT),
    )
    priority = forms.ChoiceField(
        required=False,
        choices=[("", "All priorities")] + list(Complaint.Priority.choices),
        widget=forms.Select(attrs=SELECT),
    )
    category = forms.ModelChoiceField(
        required=False,
        queryset=Category.objects.all(),
        empty_label="All categories",
        widget=forms.Select(attrs=SELECT),
    )
