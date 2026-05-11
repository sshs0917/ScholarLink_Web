from django.db import models
from django.contrib.auth.models import User

class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    nickname = models.CharField(max_length=50, blank=True, verbose_name="昵称")
    avatar = models.ImageField(upload_to='avatars/', default='avatars/default.png', verbose_name="头像")

    def __str__(self):
        return f"{self.user.username} 的个人资料"

class Folder(models.Model):
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='folders')
    name = models.CharField(max_length=100)
    parent = models.ForeignKey('self', null=True, blank=True, on_delete=models.CASCADE, related_name='children')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

class Tag(models.Model):
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='tags')
    name = models.CharField(max_length=50)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('owner', 'name')

    def __str__(self):
        return self.name

class Document(models.Model):
    STATUS_CHOICES = [
        ('unread', '未读'),
        ('read', '已读'),
        ('focus', '重点'),
    ]
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='documents')
    folder = models.ForeignKey(Folder, null=True, blank=True, on_delete=models.SET_NULL, related_name='documents')
    title = models.CharField(max_length=500)
    file = models.FileField(upload_to='docs/', blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='unread')
    tags = models.ManyToManyField(Tag, blank=True, related_name='documents')
    authors = models.CharField(max_length=1000, blank=True, default='')
    year = models.CharField(max_length=10, blank=True, default='')
    journal = models.CharField(max_length=500, blank=True, default='')
    volume = models.CharField(max_length=50, blank=True, default='')
    number = models.CharField(max_length=50, blank=True, default='')
    pages = models.CharField(max_length=50, blank=True, default='')
    doi = models.CharField(max_length=100, blank=True, default='')
    url = models.URLField(max_length=500, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title
