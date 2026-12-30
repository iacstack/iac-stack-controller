// Package v1beta1 exposes the additional served representation. The controller
// keeps its single alpha watch and stored objects are not rewritten.
package v1beta1

import (
	alpha "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	"k8s.io/apimachinery/pkg/runtime/schema"
)

type StackSpec = alpha.StackSpec
type RunRequestSpec = alpha.RunRequestSpec

var GroupVersion = schema.GroupVersion{Group: "iacstack.io", Version: "v1beta1"}
var IaCStackReconcileRequestGVK = GroupVersion.WithKind("IaCStackReconcileRequest")
var IaCStackReconcileRequestListGVK = GroupVersion.WithKind("IaCStackReconcileRequestList")
var IaCStackReconcileRequestGVR = GroupVersion.WithResource("iacstackreconcilerequests")
var IaCStackClaimGVK = GroupVersion.WithKind("IaCStackClaim")
var IaCStackClaimListGVK = GroupVersion.WithKind("IaCStackClaimList")
var IaCStackClaimGVR = GroupVersion.WithResource("iacstackclaims")
var IaCStackRetryRequestGVK = GroupVersion.WithKind("IaCStackRetryRequest")
var IaCStackRetryRequestListGVK = GroupVersion.WithKind("IaCStackRetryRequestList")
var IaCStackRetryRequestGVR = GroupVersion.WithResource("iacstackretryrequests")
var IaCStackApprovalGVK = GroupVersion.WithKind("IaCStackApproval")
var IaCStackApprovalListGVK = GroupVersion.WithKind("IaCStackApprovalList")
var IaCStackApprovalGVR = GroupVersion.WithResource("iacstackapprovals")
var IaCStackGVK = GroupVersion.WithKind("IaCStack")
var IaCStackListGVK = GroupVersion.WithKind("IaCStackList")
var IaCStackGVR = GroupVersion.WithResource("iacstacks")
var IaCStackRunRequestGVK = GroupVersion.WithKind("IaCStackRunRequest")
var IaCStackRunRequestListGVK = GroupVersion.WithKind("IaCStackRunRequestList")
var IaCStackRunRequestGVR = GroupVersion.WithResource("iacstackrunrequests")
var IaCStackCheckRequestGVK = GroupVersion.WithKind("IaCStackCheckRequest")
var IaCStackCheckRequestListGVK = GroupVersion.WithKind("IaCStackCheckRequestList")
var IaCStackCheckRequestGVR = GroupVersion.WithResource("iacstackcheckrequests")
