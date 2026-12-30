package catalog

import (
	"fmt"
	"reflect"
	"testing"
)

func TestVariantParameterLimits(t *testing.T) {
	for _, count := range []int{32, 33} {
		for _, depth := range []int{8, 9} {
			t.Run(fmt.Sprintf("%d-parameters-depth-%d", count, depth), func(t *testing.T) {
				rule := Rule{Type: "boolean", Required: true}
				var value any = false
				for i := 1; i < depth; i++ {
					inner := rule
					if i%2 == 1 {
						rule = Rule{Type: "array", Items: &inner, Required: true}
						value = []any{value}
					} else {
						rule = Rule{Type: "object", Properties: Rules{"v": inner}, Required: true}
						value = Object{"v": value}
					}
				}
				rules := Rules{"nested": rule}
				params := Object{"nested": value}
				for i := 1; i < count; i++ {
					k := fmt.Sprintf("param%d", i)
					rules[k] = Rule{Type: "integer", Required: true}
					params[k] = int64(i - 1)
				}
				result, err := rules.Resolve(params)
				if count > 32 || depth > 8 {
					if err == nil || result != nil {
						t.Fatal("accepted out-of-contract input")
					}
				} else if err != nil || !reflect.DeepEqual(result, params) {
					t.Fatal("lost typed value", err)
				}
			})
		}
	}
}
