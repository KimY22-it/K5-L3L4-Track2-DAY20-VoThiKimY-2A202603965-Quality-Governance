package orders_authz

import rego.v1

default allow := false

allow if {
    reason == "ALLOW_REGION"
}

trusted_principal if {
    is_object(input.principal)
    is_object(input.request)
    is_string(input.principal.principal_id)
    input.principal.principal_id == input.request.principal_id
}

valid_region if {
    input.principal.region in {"NORTH", "CENTRAL", "SOUTH"}
    input.request.region == input.principal.region
}

reason := "UNKNOWN_PRINCIPAL" if {
    not trusted_principal
} else := "ROLE_DENIED" if {
    object.get(input.principal, "role", null) != "agent"
} else := "ACTION_DENIED" if {
    object.get(input.request, "action", null) != "read"
} else := "RESOURCE_DENIED" if {
    object.get(input.request, "resource", null) != "orders_agent"
} else := "REGION_DENIED" if {
    not valid_region
} else := "ALLOW_REGION"

region := input.principal.region if {
    allow
}
