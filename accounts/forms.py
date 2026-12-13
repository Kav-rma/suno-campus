"""
Forms for registration, login and profile editing.

A Django form does three jobs: it renders the HTML inputs, it validates what
comes back, and it converts the cleaned values into Python objects. The
JavaScript validation in the browser is only a convenience - THIS is the
validation that actually protects the database, because a user can always
bypass the browser.
"""

from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import Department, StaffProfile, StudentProfile, User

# Applied to every widget so the form picks up Bootstrap styling.
CONTROL = {"class": "form-control"}
SELECT = {"class": "form-select"}


class StudentRegistrationForm(UserCreationForm):
    """
    Public sign-up form. Only students may self-register; staff and admin
    accounts are created by an administrator, because you cannot allow a
    stranger on the internet to grant themselves staff powers.
    """

    first_name = forms.CharField(max_length=30, widget=forms.TextInput(attrs=CONTROL))
    last_name = forms.CharField(max_length=30, required=False,
                                widget=forms.TextInput(attrs=CONTROL))
    email = forms.EmailField(widget=forms.EmailInput(attrs=CONTROL))
    phone = forms.CharField(max_length=15, required=False,
                            widget=forms.TextInput(attrs=CONTROL))
    roll_number = forms.CharField(max_length=20, widget=forms.TextInput(attrs=CONTROL))
    course = forms.CharField(max_length=100, required=False,
                             widget=forms.TextInput(attrs=CONTROL))
    year_of_study = forms.IntegerField(
        required=False, min_value=1, max_value=6,
        widget=forms.NumberInput(attrs=CONTROL),
    )
    hostel_block = forms.CharField(max_length=50, required=False,
                                   widget=forms.TextInput(attrs=CONTROL))
    room_number = forms.CharField(max_length=20, required=False,
                                  widget=forms.TextInput(attrs=CONTROL))

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email", "phone"]
        widgets = {"username": forms.TextInput(attrs=CONTROL)}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # UserCreationForm builds the two password fields itself, so we style
        # them here rather than redeclaring them.
        self.fields["password1"].widget.attrs.update(CONTROL)
        self.fields["password2"].widget.attrs.update(CONTROL)
        self.fields["username"].help_text = "Letters, digits and @ . + - _ only."

    def clean_email(self):
        email = self.cleaned_data["email"].lower().strip()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def clean_roll_number(self):
        roll = self.cleaned_data["roll_number"].upper().strip()
        if StudentProfile.objects.filter(roll_number__iexact=roll).exists():
            raise forms.ValidationError("This roll number is already registered.")
        return roll

    def save(self, commit=True):
        """Create the User and its StudentProfile together."""
        user = super().save(commit=False)
        user.role = User.Role.STUDENT
        user.email = self.cleaned_data["email"]
        user.phone = self.cleaned_data.get("phone", "")
        if commit:
            user.save()
            StudentProfile.objects.create(
                user=user,
                roll_number=self.cleaned_data["roll_number"],
                course=self.cleaned_data.get("course", ""),
                year_of_study=self.cleaned_data.get("year_of_study"),
                hostel_block=self.cleaned_data.get("hostel_block", ""),
                room_number=self.cleaned_data.get("room_number", ""),
            )
        return user


class LoginForm(AuthenticationForm):
    """Django's login form with Bootstrap classes attached."""

    username = forms.CharField(
        widget=forms.TextInput(attrs={**CONTROL, "autofocus": True,
                                      "placeholder": "Username"})
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={**CONTROL, "placeholder": "Password"})
    )


class ProfileForm(forms.ModelForm):
    """Lets any logged-in user edit their own basic details."""

    class Meta:
        model = User
        fields = ["first_name", "last_name", "email", "phone"]
        widgets = {
            "first_name": forms.TextInput(attrs=CONTROL),
            "last_name": forms.TextInput(attrs=CONTROL),
            "email": forms.EmailInput(attrs=CONTROL),
            "phone": forms.TextInput(attrs=CONTROL),
        }

    def clean_email(self):
        email = self.cleaned_data["email"].lower().strip()
        # exclude(pk=...) so the user's own current email is not a clash.
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Another account already uses this email.")
        return email


class StudentProfileForm(forms.ModelForm):
    class Meta:
        model = StudentProfile
        fields = ["course", "year_of_study", "hostel_block", "room_number"]
        widgets = {
            "course": forms.TextInput(attrs=CONTROL),
            "year_of_study": forms.NumberInput(attrs=CONTROL),
            "hostel_block": forms.TextInput(attrs=CONTROL),
            "room_number": forms.TextInput(attrs=CONTROL),
        }


class StaffCreationForm(UserCreationForm):
    """Used by the admin to create a staff account."""

    first_name = forms.CharField(max_length=30, widget=forms.TextInput(attrs=CONTROL))
    last_name = forms.CharField(max_length=30, required=False,
                                widget=forms.TextInput(attrs=CONTROL))
    email = forms.EmailField(widget=forms.EmailInput(attrs=CONTROL))
    phone = forms.CharField(max_length=15, required=False,
                            widget=forms.TextInput(attrs=CONTROL))
    employee_id = forms.CharField(max_length=20, widget=forms.TextInput(attrs=CONTROL))
    department = forms.ModelChoiceField(
        queryset=Department.objects.filter(is_active=True),
        widget=forms.Select(attrs=SELECT),
    )
    designation = forms.CharField(max_length=100, required=False,
                                  widget=forms.TextInput(attrs=CONTROL))

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email", "phone"]
        widgets = {"username": forms.TextInput(attrs=CONTROL)}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password1"].widget.attrs.update(CONTROL)
        self.fields["password2"].widget.attrs.update(CONTROL)

    def clean_email(self):
        email = self.cleaned_data["email"].lower().strip()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def clean_employee_id(self):
        emp = self.cleaned_data["employee_id"].upper().strip()
        if StaffProfile.objects.filter(employee_id__iexact=emp).exists():
            raise forms.ValidationError("This employee ID is already in use.")
        return emp

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.STAFF
        user.email = self.cleaned_data["email"]
        user.phone = self.cleaned_data.get("phone", "")
        if commit:
            user.save()
            StaffProfile.objects.create(
                user=user,
                employee_id=self.cleaned_data["employee_id"],
                department=self.cleaned_data["department"],
                designation=self.cleaned_data.get("designation", ""),
            )
        return user


class DepartmentForm(forms.ModelForm):
    class Meta:
        model = Department
        fields = ["name", "code", "description", "is_active"]
        widgets = {
            "name": forms.TextInput(attrs=CONTROL),
            "code": forms.TextInput(attrs=CONTROL),
            "description": forms.Textarea(attrs={**CONTROL, "rows": 3}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def clean_code(self):
        return self.cleaned_data["code"].upper().strip()
