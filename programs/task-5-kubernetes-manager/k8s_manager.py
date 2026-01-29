"""
Kubernetes Deployment Manager - GitOps-first Infrastructure Automation
Supports: Multi-cluster management, rollout/rollback, cost optimization, health monitoring
Market pricing: Premium DevOps skill ($300-450/hr), enterprise critical infrastructure
"""

import json
import yaml
from dataclasses import dataclass, field, asdict
from typing import Optional, List, Dict, Any, Tuple
from enum import Enum
from datetime import datetime, timedelta
import hashlib


class Environment(Enum):
    """Deployment environments"""
    DEVELOPMENT = "dev"
    STAGING = "staging"
    PRODUCTION = "prod"
    DISASTER_RECOVERY = "dr"


class K8sResourceKind(Enum):
    """Kubernetes resource types"""
    DEPLOYMENT = "Deployment"
    SERVICE = "Service"
    INGRESS = "Ingress"
    CONFIGMAP = "ConfigMap"
    SECRET = "Secret"
    STATEFULSET = "StatefulSet"
    DAEMONSET = "DaemonSet"
    JOB = "Job"
    CRONJOB = "CronJob"
    PERSISTENTVOLUME = "PersistentVolume"


class DeploymentStrategy(Enum):
    """Deployment strategies"""
    ROLLING = "rolling"
    BLUE_GREEN = "blue_green"
    CANARY = "canary"
    RECREATE = "recreate"


class HealthStatus(Enum):
    """Pod health status"""
    HEALTHY = "healthy"
    UNHEALTHY = "unhealthy"
    WARNING = "warning"
    UNKNOWN = "unknown"


@dataclass
class Resource:
    """K8s resource specification"""
    kind: K8sResourceKind
    name: str
    namespace: str = "default"
    labels: Dict[str, str] = field(default_factory=dict)
    annotations: Dict[str, str] = field(default_factory=dict)
    spec: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict:
        """Convert to Kubernetes manifest"""
        return {
            "apiVersion": "apps/v1" if self.kind in [K8sResourceKind.DEPLOYMENT, K8sResourceKind.STATEFULSET] else "v1",
            "kind": self.kind.value,
            "metadata": {
                "name": self.name,
                "namespace": self.namespace,
                "labels": self.labels,
                "annotations": self.annotations
            },
            "spec": self.spec
        }
    
    def to_yaml(self) -> str:
        """Convert to YAML manifest"""
        return yaml.dump(self.to_dict(), default_flow_style=False, sort_keys=False)


@dataclass
class Pod:
    """Pod information and health"""
    name: str
    namespace: str
    cluster: str
    status: HealthStatus
    ready_containers: int
    total_containers: int
    cpu_usage: float  # millicores
    memory_usage: float  # MB
    uptime_seconds: int
    restart_count: int = 0
    last_restart: Optional[datetime] = None
    
    def get_utilization(self) -> Dict[str, float]:
        """Get resource utilization"""
        return {
            "cpu_millicores": self.cpu_usage,
            "memory_mb": self.memory_usage,
            "ready_ratio": self.ready_containers / self.total_containers if self.total_containers > 0 else 0
        }
    
    def is_healthy(self) -> bool:
        """Check if pod is healthy"""
        return (self.status == HealthStatus.HEALTHY and 
                self.ready_containers == self.total_containers and
                self.restart_count < 3)
    
    def get_age_hours(self) -> float:
        """Get pod age in hours"""
        return self.uptime_seconds / 3600


@dataclass
class Deployment:
    """Deployment configuration and status"""
    name: str
    namespace: str
    cluster: str
    environment: Environment
    image: str
    replicas: int
    desired_replicas: int
    ready_replicas: int
    strategy: DeploymentStrategy
    rollout_history: List[Dict] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.now)
    
    def get_progress(self) -> float:
        """Get deployment progress (0-100%)"""
        if self.desired_replicas == 0:
            return 100.0
        return (self.ready_replicas / self.desired_replicas) * 100
    
    def is_ready(self) -> bool:
        """Check if deployment is ready"""
        return self.ready_replicas == self.desired_replicas
    
    def add_rollout_entry(self, image: str, status: str, message: str = "") -> None:
        """Record rollout event"""
        self.rollout_history.append({
            "image": image,
            "status": status,
            "message": message,
            "timestamp": datetime.now().isoformat()
        })
    
    def get_current_version(self) -> str:
        """Extract version from image"""
        return self.image.split(":")[-1] if ":" in self.image else "latest"


@dataclass
class Cluster:
    """Kubernetes cluster"""
    name: str
    cloud_provider: str  # aws, gcp, azure, on-prem
    region: str
    version: str
    node_count: int
    nodes: List[Dict] = field(default_factory=list)
    deployments: List[Deployment] = field(default_factory=list)
    cost_per_month_usd: float = 0.0
    
    def get_node_capacity(self) -> Dict[str, float]:
        """Get total cluster capacity"""
        total_cpu = total_memory = 0
        for node in self.nodes:
            total_cpu += node.get("capacity_cpu", 0)
            total_memory += node.get("capacity_memory", 0)
        return {"cpu": total_cpu, "memory": total_memory}
    
    def get_node_allocation(self) -> Dict[str, float]:
        """Get total resource allocation"""
        total_cpu = total_memory = 0
        for node in self.nodes:
            total_cpu += node.get("allocated_cpu", 0)
            total_memory += node.get("allocated_memory", 0)
        return {"cpu": total_cpu, "memory": total_memory}
    
    def get_utilization_percent(self) -> Dict[str, float]:
        """Get cluster utilization percentage"""
        capacity = self.get_node_capacity()
        allocation = self.get_node_allocation()
        
        cpu_pct = (allocation["cpu"] / capacity["cpu"] * 100) if capacity["cpu"] > 0 else 0
        mem_pct = (allocation["memory"] / capacity["memory"] * 100) if capacity["memory"] > 0 else 0
        
        return {"cpu": cpu_pct, "memory": mem_pct}


@dataclass
class HelmChart:
    """Helm chart configuration"""
    name: str
    chart_name: str
    version: str
    namespace: str
    values: Dict[str, Any] = field(default_factory=dict)
    environment: Optional[Environment] = None
    
    def to_command(self) -> str:
        """Generate Helm install/upgrade command"""
        values_str = " ".join([f"--set {k}={v}" for k, v in self.values.items()])
        return f"helm upgrade --install {self.name} {self.chart_name} --version {self.version} -n {self.namespace} {values_str}"


@dataclass
class RolloutStrategy:
    """Rollout configuration"""
    strategy: DeploymentStrategy
    max_surge: int = 1
    max_unavailable: int = 0
    min_ready_seconds: int = 10
    progress_deadline_seconds: int = 600
    canary_weight: int = 10  # For canary deployment
    canary_duration_minutes: int = 15
    
    def to_dict(self) -> Dict:
        """Convert to Kubernetes rollout spec"""
        spec = {
            "type": self.strategy.value,
            "progressDeadlineSeconds": self.progress_deadline_seconds
        }
        
        if self.strategy != DeploymentStrategy.RECREATE:
            spec["rollingUpdate"] = {
                "maxSurge": self.max_surge,
                "maxUnavailable": self.max_unavailable
            }
        
        return spec


class ManifestGenerator:
    """
    Generates Kubernetes manifests from high-level specifications.
    Supports multi-environment configurations and best practices.
    """
    
    def __init__(self):
        self.manifests: List[Dict] = []
    
    def generate_deployment(self, app_name: str, image: str, replicas: int,
                          cpu_req: str = "250m", memory_req: str = "256Mi",
                          cpu_limit: str = "500m", memory_limit: str = "512Mi",
                          environment: Environment = Environment.PRODUCTION,
                          strategy: DeploymentStrategy = DeploymentStrategy.ROLLING) -> Dict:
        """
        Generate deployment manifest with best practices.
        """
        labels = {
            "app": app_name,
            "environment": environment.value,
            "managed-by": "k8s-manager"
        }
        
        spec = {
            "replicas": replicas,
            "selector": {"matchLabels": {"app": app_name}},
            "template": {
                "metadata": {"labels": labels},
                "spec": {
                    "containers": [{
                        "name": app_name,
                        "image": image,
                        "imagePullPolicy": "IfNotPresent",
                        "ports": [{"containerPort": 8080}],
                        "resources": {
                            "requests": {"cpu": cpu_req, "memory": memory_req},
                            "limits": {"cpu": cpu_limit, "memory": memory_limit}
                        },
                        "livenessProbe": {
                            "httpGet": {"path": "/health", "port": 8080},
                            "initialDelaySeconds": 30,
                            "periodSeconds": 10
                        },
                        "readinessProbe": {
                            "httpGet": {"path": "/ready", "port": 8080},
                            "initialDelaySeconds": 5,
                            "periodSeconds": 5
                        }
                    }],
                    "restartPolicy": "Always",
                    "affinity": {
                        "podAntiAffinity": {
                            "preferredDuringSchedulingIgnoredDuringExecution": [{
                                "weight": 100,
                                "podAffinityTerm": {
                                    "labelSelector": {"matchLabels": {"app": app_name}},
                                    "topologyKey": "kubernetes.io/hostname"
                                }
                            }]
                        }
                    }
                }
            }
        }
        
        # Apply rollout strategy
        rollout = RolloutStrategy(strategy)
        spec.update(rollout.to_dict())
        
        resource = Resource(
            kind=K8sResourceKind.DEPLOYMENT,
            name=app_name,
            namespace=environment.value,
            labels=labels,
            spec=spec
        )
        
        manifest = resource.to_dict()
        self.manifests.append(manifest)
        return manifest
    
    def generate_service(self, app_name: str, port: int = 80,
                        target_port: int = 8080, service_type: str = "ClusterIP") -> Dict:
        """Generate service manifest"""
        labels = {"app": app_name}
        
        spec = {
            "type": service_type,
            "selector": {"app": app_name},
            "ports": [{
                "protocol": "TCP",
                "port": port,
                "targetPort": target_port
            }]
        }
        
        resource = Resource(
            kind=K8sResourceKind.SERVICE,
            name=app_name,
            labels=labels,
            spec=spec
        )
        
        manifest = resource.to_dict()
        self.manifests.append(manifest)
        return manifest
    
    def generate_ingress(self, app_name: str, hostname: str, path: str = "/") -> Dict:
        """Generate ingress manifest"""
        spec = {
            "rules": [{
                "host": hostname,
                "http": {
                    "paths": [{
                        "path": path,
                        "pathType": "Prefix",
                        "backend": {
                            "service": {
                                "name": app_name,
                                "port": {"number": 80}
                            }
                        }
                    }]
                }
            }]
        }
        
        resource = Resource(
            kind=K8sResourceKind.INGRESS,
            name=f"{app_name}-ingress",
            spec=spec
        )
        
        manifest = resource.to_dict()
        self.manifests.append(manifest)
        return manifest
    
    def generate_configmap(self, app_name: str, config_data: Dict) -> Dict:
        """Generate ConfigMap manifest"""
        spec = {"data": config_data}
        
        resource = Resource(
            kind=K8sResourceKind.CONFIGMAP,
            name=f"{app_name}-config",
            spec=spec
        )
        
        manifest = resource.to_dict()
        self.manifests.append(manifest)
        return manifest
    
    def export_yaml(self) -> str:
        """Export all manifests as YAML"""
        yaml_content = ""
        for manifest in self.manifests:
            yaml_content += yaml.dump(manifest, default_flow_style=False, sort_keys=False)
            yaml_content += "\n---\n"
        return yaml_content


class RolloutManager:
    """
    Manages deployment rollouts with automatic rollback and progress tracking.
    """
    
    def __init__(self):
        self.active_rollouts: Dict[str, Dict] = {}
        self.rollout_history: List[Dict] = []
    
    def start_rolling_deployment(self, deployment: Deployment, new_image: str) -> Dict:
        """
        Start rolling deployment (gradual replica replacement).
        """
        rollout_id = f"{deployment.cluster}_{deployment.name}_{datetime.now().timestamp()}"
        
        rollout = {
            "rollout_id": rollout_id,
            "deployment": f"{deployment.namespace}/{deployment.name}",
            "cluster": deployment.cluster,
            "old_image": deployment.image,
            "new_image": new_image,
            "strategy": "rolling",
            "start_time": datetime.now().isoformat(),
            "status": "in_progress",
            "progress": 0,
            "replicas": deployment.replicas,
            "ready_replicas": 0
        }
        
        self.active_rollouts[rollout_id] = rollout
        deployment.add_rollout_entry(new_image, "started", "Rolling deployment initiated")
        return rollout
    
    def start_blue_green_deployment(self, deployment: Deployment, new_image: str) -> Dict:
        """
        Blue-Green deployment: Create new version (green) alongside current (blue).
        """
        rollout_id = f"{deployment.cluster}_{deployment.name}_bg_{datetime.now().timestamp()}"
        
        rollout = {
            "rollout_id": rollout_id,
            "deployment": f"{deployment.namespace}/{deployment.name}",
            "cluster": deployment.cluster,
            "old_image": deployment.image,
            "new_image": new_image,
            "strategy": "blue_green",
            "start_time": datetime.now().isoformat(),
            "status": "deploying_green",
            "blue_replicas": deployment.replicas,
            "green_replicas": 0,
            "verification_tests_passed": False
        }
        
        self.active_rollouts[rollout_id] = rollout
        deployment.add_rollout_entry(new_image, "blue_green_started", "Green version deploying")
        return rollout
    
    def start_canary_deployment(self, deployment: Deployment, new_image: str, 
                               canary_percentage: int = 10) -> Dict:
        """
        Canary deployment: Route small percentage of traffic to new version.
        """
        rollout_id = f"{deployment.cluster}_{deployment.name}_canary_{datetime.now().timestamp()}"
        
        canary_replicas = max(1, int(deployment.replicas * canary_percentage / 100))
        
        rollout = {
            "rollout_id": rollout_id,
            "deployment": f"{deployment.namespace}/{deployment.name}",
            "cluster": deployment.cluster,
            "old_image": deployment.image,
            "new_image": new_image,
            "strategy": "canary",
            "start_time": datetime.now().isoformat(),
            "status": "canary_running",
            "stable_replicas": deployment.replicas - canary_replicas,
            "canary_replicas": canary_replicas,
            "canary_traffic_percentage": canary_percentage,
            "error_rate_threshold": 0.05,  # 5% error threshold
            "latency_threshold_ms": 100
        }
        
        self.active_rollouts[rollout_id] = rollout
        deployment.add_rollout_entry(new_image, "canary_started", 
                                    f"Canary with {canary_percentage}% traffic deployed")
        return rollout
    
    def complete_rollout(self, rollout_id: str) -> Dict:
        """Complete active rollout"""
        if rollout_id not in self.active_rollouts:
            return {"status": "error", "message": "Rollout not found"}
        
        rollout = self.active_rollouts[rollout_id]
        rollout["status"] = "completed"
        rollout["end_time"] = datetime.now().isoformat()
        
        self.rollout_history.append(rollout)
        del self.active_rollouts[rollout_id]
        
        return rollout
    
    def rollback_deployment(self, deployment: Deployment, previous_image: str) -> Dict:
        """Rollback to previous version"""
        rollback = {
            "deployment": f"{deployment.namespace}/{deployment.name}",
            "cluster": deployment.cluster,
            "from_image": deployment.image,
            "to_image": previous_image,
            "timestamp": datetime.now().isoformat(),
            "status": "rolling_back",
            "reason": "manual_or_automatic"
        }
        
        self.rollout_history.append(rollback)
        deployment.add_rollout_entry(previous_image, "rolled_back", "Deployment rolled back")
        
        return rollback


class HealthMonitor:
    """
    Monitors cluster and deployment health.
    Provides alerts and remediation suggestions.
    """
    
    def __init__(self):
        self.health_checks: List[Dict] = []
        self.alerts: List[Dict] = []
    
    def check_pod_health(self, pod: Pod) -> Dict:
        """Evaluate pod health"""
        health_check = {
            "pod": pod.name,
            "namespace": pod.namespace,
            "cluster": pod.cluster,
            "timestamp": datetime.now().isoformat(),
            "status": pod.status.value,
            "issues": [],
            "recommendations": []
        }
        
        # Check readiness
        if pod.ready_containers < pod.total_containers:
            health_check["issues"].append(
                f"Not all containers ready: {pod.ready_containers}/{pod.total_containers}"
            )
            health_check["recommendations"].append("Check pod logs for startup errors")
        
        # Check restarts
        if pod.restart_count > 2:
            health_check["issues"].append(f"High restart count: {pod.restart_count}")
            health_check["recommendations"].append("Investigate crashes - check logs")
        
        # Check resource usage
        if pod.cpu_usage > 400:  # >400 millicores
            health_check["issues"].append(f"High CPU usage: {pod.cpu_usage}m")
            health_check["recommendations"].append("Consider increasing CPU limits")
        
        if pod.memory_usage > 400:  # >400MB
            health_check["issues"].append(f"High memory usage: {pod.memory_usage}MB")
            health_check["recommendations"].append("Consider increasing memory limits")
        
        self.health_checks.append(health_check)
        return health_check
    
    def check_deployment_health(self, deployment: Deployment) -> Dict:
        """Evaluate deployment health"""
        health_check = {
            "deployment": deployment.name,
            "namespace": deployment.namespace,
            "cluster": deployment.cluster,
            "timestamp": datetime.now().isoformat(),
            "progress": deployment.get_progress(),
            "is_ready": deployment.is_ready(),
            "issues": [],
            "recommendations": []
        }
        
        # Check replica status
        if not deployment.is_ready():
            health_check["issues"].append(
                f"Deployment not ready: {deployment.ready_replicas}/{deployment.desired_replicas} replicas"
            )
            health_check["recommendations"].append("Check pod logs and events")
        
        # Check age (warn if too old without updates)
        age_days = (datetime.now() - deployment.created_at).days
        if age_days > 30:
            health_check["issues"].append(f"Deployment not updated in {age_days} days")
            health_check["recommendations"].append("Consider updating base image for security")
        
        self.health_checks.append(health_check)
        return health_check
    
    def check_cluster_health(self, cluster: Cluster) -> Dict:
        """Evaluate cluster health"""
        utilization = cluster.get_utilization_percent()
        
        health_check = {
            "cluster": cluster.name,
            "timestamp": datetime.now().isoformat(),
            "node_count": cluster.node_count,
            "utilization": utilization,
            "issues": [],
            "recommendations": []
        }
        
        # Check utilization
        if utilization["cpu"] > 80:
            health_check["issues"].append(f"High CPU utilization: {utilization['cpu']:.1f}%")
            health_check["recommendations"].append("Consider scaling nodes")
        
        if utilization["memory"] > 85:
            health_check["issues"].append(f"High memory utilization: {utilization['memory']:.1f}%")
            health_check["recommendations"].append("Consider scaling nodes or reducing replicas")
        
        # Check node health
        unhealthy_nodes = [n for n in cluster.nodes if n.get("status") != "healthy"]
        if unhealthy_nodes:
            health_check["issues"].append(f"{len(unhealthy_nodes)} unhealthy nodes")
            health_check["recommendations"].append("Investigate node issues")
        
        self.health_checks.append(health_check)
        return health_check


class CostOptimizer:
    """
    Analyzes cluster costs and provides optimization recommendations.
    """
    
    def __init__(self):
        self.cost_analyses: List[Dict] = []
    
    def analyze_cluster_costs(self, cluster: Cluster) -> Dict:
        """Analyze cluster spending and optimization opportunities"""
        utilization = cluster.get_utilization_percent()
        
        analysis = {
            "cluster": cluster.name,
            "timestamp": datetime.now().isoformat(),
            "current_cost_monthly": cluster.cost_per_month_usd,
            "utilization": utilization,
            "optimization_opportunities": [],
            "estimated_savings": 0
        }
        
        # Right-sizing recommendations
        if utilization["cpu"] < 30:
            reduction = 0.25  # Can reduce by 25%
            savings = cluster.cost_per_month_usd * reduction
            analysis["optimization_opportunities"].append({
                "category": "right_sizing_cpu",
                "description": "CPU utilization is low (< 30%)",
                "action": "Consider smaller instance types",
                "estimated_savings": savings
            })
            analysis["estimated_savings"] += savings
        
        # Reserved instances recommendation
        if cluster.cost_per_month_usd > 5000:
            ri_savings = cluster.cost_per_month_usd * 0.30  # 30% RI discount typical
            analysis["optimization_opportunities"].append({
                "category": "reserved_instances",
                "description": "High cluster spend",
                "action": "Purchase reserved instances",
                "estimated_savings": ri_savings,
                "payback_period_months": 12
            })
            analysis["estimated_savings"] += ri_savings
        
        # Spot instances for non-critical workloads
        analysis["optimization_opportunities"].append({
            "category": "spot_instances",
            "description": "Use spot instances for batch/non-critical",
            "action": "Enable spot instance support",
            "estimated_savings": cluster.cost_per_month_usd * 0.15
        })
        analysis["estimated_savings"] += cluster.cost_per_month_usd * 0.15
        
        self.cost_analyses.append(analysis)
        return analysis


class KubernetesManager:
    """
    Master orchestration for Kubernetes cluster management.
    Coordinates all deployment, monitoring, and optimization functions.
    """
    
    def __init__(self):
        self.clusters: Dict[str, Cluster] = {}
        self.deployments: Dict[str, Deployment] = {}
        self.manifest_generator = ManifestGenerator()
        self.rollout_manager = RolloutManager()
        self.health_monitor = HealthMonitor()
        self.cost_optimizer = CostOptimizer()
        self.operation_log: List[Dict] = []
    
    def register_cluster(self, cluster: Cluster) -> None:
        """Register new cluster"""
        self.clusters[cluster.name] = cluster
        self.operation_log.append({
            "operation": "cluster_registered",
            "cluster": cluster.name,
            "timestamp": datetime.now().isoformat()
        })
    
    def register_deployment(self, deployment: Deployment) -> None:
        """Register deployment"""
        deployment_id = f"{deployment.cluster}/{deployment.namespace}/{deployment.name}"
        self.deployments[deployment_id] = deployment
    
    def generate_application_bundle(self, app_name: str, image: str, replicas: int,
                                   hostname: str, config: Dict) -> str:
        """
        Generate complete application deployment bundle (manifests).
        Includes deployment, service, ingress, and configmap.
        """
        self.manifest_generator.generate_deployment(app_name, image, replicas)
        self.manifest_generator.generate_service(app_name)
        self.manifest_generator.generate_ingress(app_name, hostname)
        if config:
            self.manifest_generator.generate_configmap(app_name, config)
        
        return self.manifest_generator.export_yaml()
    
    def get_system_summary(self) -> Dict:
        """Get comprehensive system status"""
        return {
            "timestamp": datetime.now().isoformat(),
            "clusters_count": len(self.clusters),
            "deployments_count": len(self.deployments),
            "active_rollouts": len(self.rollout_manager.active_rollouts),
            "recent_alerts": len([a for a in self.health_monitor.alerts if 
                                (datetime.now() - datetime.fromisoformat(a["timestamp"])).seconds < 3600]),
            "total_monthly_cost": sum(c.cost_per_month_usd for c in self.clusters.values()),
            "optimization_potential": sum(
                a.get("estimated_savings", 0) 
                for a in self.cost_optimizer.cost_analyses
            )
        }
