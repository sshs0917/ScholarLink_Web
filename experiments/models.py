from django.db import models
from django.contrib.auth.models import User


class Project(models.Model):
    name = models.CharField(max_length=100, verbose_name="课题组/项目名称")
    description = models.TextField(blank=True, verbose_name="项目描述")

    # --- 新增这一行：记录谁是老大 ---
    # 使用 null=True 是为了兼容你数据库里之前已经建好的测试课题组
    creator = models.ForeignKey(User, on_delete=models.CASCADE, related_name='created_projects', verbose_name="创建者",
                                null=True)

    members = models.ManyToManyField(User, related_name='projects', verbose_name="小组成员")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Experiment(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='experiments')
    name = models.CharField(max_length=100, verbose_name="实验名称")
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="创建者")
    created_at = models.DateTimeField(auto_now_add=True)
    parameter_keys = models.JSONField(default=list, blank=True, verbose_name="参数列定义")
    metric_keys = models.JSONField(default=list, blank=True, verbose_name="指标列定义")

    def __str__(self):
        return f"[{self.project.name}] {self.name}"


class ExperimentData(models.Model):
    experiment = models.ForeignKey(Experiment, on_delete=models.CASCADE, related_name='data_records')
    # 核心需求：记录是团队里谁上传的
    uploaded_by = models.ForeignKey(User, on_delete=models.CASCADE, verbose_name="上传者")

    # 核心需求：JSONField 实现动态字段
    parameters = models.JSONField(default=dict, verbose_name="实验设置(超参数等)")
    metrics = models.JSONField(default=dict, verbose_name="评价指标结果")

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="上传时间")

    def __str__(self):
        return f"{self.experiment.name} 数据项 - {self.created_at.strftime('%m-%d %H:%M')}"

class JoinRequest(models.Model):
    STATUS_CHOICES = (
        ('pending', '待审批'),
        ('approved', '已通过'),
        ('rejected', '已拒绝'),
    )
    user = models.ForeignKey(User, on_delete=models.CASCADE, verbose_name="申请人")
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='join_requests', verbose_name="目标课题组")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending', verbose_name="状态")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="申请时间")

    def __str__(self):
        return f"{self.user.username} 申请加入 {self.project.name}"