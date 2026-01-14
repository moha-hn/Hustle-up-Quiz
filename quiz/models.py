import uuid
from django.db import models

class QuizSubmission(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    payload = models.JSONField(default=dict)

    def __str__(self):
        return str(self.id)
