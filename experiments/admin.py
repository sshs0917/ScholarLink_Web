from django.contrib import admin
from .models import Project, Experiment, ExperimentData, JoinRequest

admin.site.site_header = "ScholarLink 后台管理"
admin.site.site_title = "ScholarLink 管理员端"
admin.site.index_title = "科研数据与成员控制台"

@admin.register(JoinRequest)
class JoinRequestAdmin(admin.ModelAdmin):
    list_display = ('user', 'project', 'status', 'created_at')
    list_filter = ('status', 'project')
    actions = ['approve_selected', 'reject_selected'] # 增加批量审批功能

    def approve_selected(self, request, queryset):
        for req in queryset:
            req.status = 'approved'
            req.project.members.add(req.user)
            req.save()
        self.message_user(request, "选中的申请已批量通过")
    approve_selected.short_description = "批量通过选中的申请"

    def reject_selected(self, request, queryset):
        queryset.update(status='rejected')
        self.message_user(request, "选中的申请已批量拒绝")
    reject_selected.short_description = "批量拒绝选中的申请"



# 1. 注册课题组模型
@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    # 在列表页显示的字段
    list_display = ('id', 'name', 'creator', 'created_at')
    # 允许搜索的字段
    search_fields = ('name', 'description')
    # 右侧筛选器
    list_filter = ('creator', 'created_at')

# 2. 注册实验模型
@admin.register(Experiment)
class ExperimentAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'project', 'created_by', 'created_at')
    list_filter = ('project', 'created_by')

# 3. 注册实验数据记录
@admin.register(ExperimentData)
class ExperimentDataAdmin(admin.ModelAdmin):
    list_display = ('id', 'experiment', 'uploaded_by', 'created_at')
    # 因为数据是 JSON 格式，我们通常只看是谁传的
    readonly_fields = ('parameters', 'metrics')

