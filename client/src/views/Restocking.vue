<template>
  <div class="restocking">
    <div class="page-header">
      <h2>{{ t('restocking.title') }}</h2>
      <p>{{ t('restocking.description') }}</p>
    </div>

    <div v-if="loading" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="error">{{ error }}</div>
    <div v-else>
      <div class="stats-grid">
        <div class="stat-card info">
          <div class="stat-label">{{ t('restocking.budget') }}</div>
          <div class="stat-value">{{ formatMoney(budget) }}</div>
        </div>
        <div class="stat-card success">
          <div class="stat-label">{{ t('restocking.allocated') }}</div>
          <div class="stat-value">{{ formatExactMoney(allocated) }}</div>
        </div>
        <div class="stat-card warning">
          <div class="stat-label">{{ t('restocking.remaining') }}</div>
          <div class="stat-value">{{ formatExactMoney(remaining) }}</div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.budget') }}</h3>
        </div>
        <div class="budget-control">
          <span class="budget-bound">{{ formatMoney(0) }}</span>
          <input
            v-model.number="budget"
            type="range"
            class="budget-slider"
            min="0"
            :max="maxBudget"
            :step="BUDGET_STEP"
            :aria-label="t('restocking.budget')"
            :disabled="submitting"
          />
          <span class="budget-bound">{{ formatMoney(maxBudget) }}</span>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.recommended') }} ({{ recommendations.length }})</h3>
        </div>

        <div v-if="recommendations.length === 0" class="empty-state">
          {{ t('restocking.noRecommendations') }}
        </div>
        <div v-else class="table-container">
          <table class="restocking-table">
            <thead>
              <tr>
                <th class="col-select">{{ t('restocking.table.select') }}</th>
                <th>{{ t('restocking.table.sku') }}</th>
                <th>{{ t('restocking.table.item') }}</th>
                <th>{{ t('restocking.table.trend') }}</th>
                <th class="col-number">{{ t('restocking.table.quantity') }}</th>
                <th class="col-number">{{ t('restocking.table.unitCost') }}</th>
                <th class="col-number">{{ t('restocking.table.lineCost') }}</th>
                <th class="col-number">{{ t('restocking.table.leadTime') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="line in recommendations" :key="line.sku">
                <td class="col-select">
                  <input
                    v-model="selectedSkus"
                    type="checkbox"
                    :value="line.sku"
                    :disabled="submitting"
                    :aria-label="line.sku"
                  />
                </td>
                <td><strong>{{ line.sku }}</strong></td>
                <td>{{ translateProductName(line.name) }}</td>
                <td>
                  <span :class="['badge', line.trend]">
                    {{ t(`trends.${line.trend}`) }}
                  </span>
                </td>
                <td class="col-number">{{ line.quantity.toLocaleString() }}</td>
                <td class="col-number">{{ formatExactMoney(line.unitCost) }}</td>
                <td class="col-number"><strong>{{ formatExactMoney(line.lineCost) }}</strong></td>
                <td class="col-number">{{ t('restocking.days', { count: line.leadTimeDays }) }}</td>
              </tr>
            </tbody>
            <tfoot>
              <tr>
                <td colspan="6" class="footer-label">{{ t('restocking.totalCost') }}</td>
                <td class="col-number"><strong>{{ formatExactMoney(allocated) }}</strong></td>
                <td class="col-number"></td>
              </tr>
              <tr>
                <td colspan="7" class="footer-label">{{ t('restocking.leadTime') }}</td>
                <td class="col-number">
                  <strong>{{ orderLeadTime === null ? '-' : t('restocking.days', { count: orderLeadTime }) }}</strong>
                </td>
              </tr>
            </tfoot>
          </table>
        </div>

        <div v-if="orderError" class="error">{{ orderError }}</div>

        <div v-if="orderResult" class="order-confirmation">
          <div class="confirmation-title">{{ t('restocking.orderPlaced') }}</div>
          <div class="confirmation-number">{{ orderResult.order_number }}</div>
          <router-link to="/orders" class="confirmation-link">{{ t('restocking.viewOrders') }}</router-link>
        </div>

        <div class="actions">
          <button
            type="button"
            class="place-order-btn"
            :disabled="selectedLines.length === 0 || submitting || !!orderResult"
            @click="placeOrder"
          >
            {{ submitting ? t('restocking.placing') : t('restocking.placeOrder') }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import { ref, computed, watch, onMounted } from 'vue'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'
import { formatCurrency, formatCurrencyWithDecimals } from '../utils/currency'

const BUDGET_STEP = 500
const TREND_RANK = { increasing: 0, stable: 1, decreasing: 2 }
const COST_EPSILON = 1e-9

const toNumber = (value) => {
  const n = Number(value)
  return Number.isFinite(n) ? n : null
}

export default {
  name: 'Restocking',
  setup() {
    const { t, currentCurrency, translateProductName } = useI18n()

    const loading = ref(true)
    const error = ref(null)
    const forecasts = ref([])
    const budget = ref(0)
    const selectedSkus = ref([])
    const submitting = ref(false)
    const orderError = ref(null)
    const orderResult = ref(null)

    // Forecasts with validated numeric fields; rows with unusable numbers are dropped
    const validForecasts = computed(() => {
      const result = []
      for (const f of forecasts.value) {
        const forecastedDemand = toNumber(f.forecasted_demand)
        const currentDemand = toNumber(f.current_demand)
        const unitCost = toNumber(f.unit_cost)
        const leadTimeDays = toNumber(f.lead_time_days)
        if (
          !f.item_sku ||
          forecastedDemand === null || forecastedDemand <= 0 ||
          currentDemand === null ||
          unitCost === null || unitCost < 0 ||
          leadTimeDays === null
        ) {
          continue
        }
        result.push({
          sku: f.item_sku,
          name: f.item_name,
          trend: f.trend,
          forecastedDemand,
          currentDemand,
          unitCost,
          leadTimeDays
        })
      }
      return result
    })

    const maxBudget = computed(() => {
      const total = validForecasts.value.reduce((sum, f) => sum + f.forecastedDemand * f.unitCost, 0)
      return Math.ceil(total / 1000) * 1000
    })

    const getGrowth = (f) => {
      if (f.currentDemand <= 0) return 0
      return (f.forecastedDemand - f.currentDemand) / f.currentDemand
    }

    const getTrendRank = (trend) => {
      return trend in TREND_RANK ? TREND_RANK[trend] : Object.keys(TREND_RANK).length
    }

    const recommendations = computed(() => {
      const budgetValue = toNumber(budget.value)
      if (budgetValue === null || budgetValue <= 0) return []

      const sorted = [...validForecasts.value].sort((a, b) => {
        const rankDiff = getTrendRank(a.trend) - getTrendRank(b.trend)
        if (rankDiff !== 0) return rankDiff
        return getGrowth(b) - getGrowth(a)
      })

      let left = budgetValue
      const lines = []
      for (const f of sorted) {
        const lineCost = f.forecastedDemand * f.unitCost
        if (lineCost <= left + COST_EPSILON) {
          lines.push({
            sku: f.sku,
            name: f.name,
            trend: f.trend,
            quantity: f.forecastedDemand,
            unitCost: f.unitCost,
            lineCost,
            leadTimeDays: f.leadTimeDays
          })
          left -= lineCost
        }
      }
      return lines
    })

    // Keep the user's unticked lines unticked when the list changes; lines that newly appear start ticked
    watch(recommendations, (lines, previousLines) => {
      const previousSkus = new Set(previousLines.map(l => l.sku))
      const stillSelected = new Set(selectedSkus.value)
      selectedSkus.value = lines
        .filter(l => stillSelected.has(l.sku) || !previousSkus.has(l.sku))
        .map(l => l.sku)
      orderError.value = null
    })

    // A confirmation only describes the selection it was placed with
    watch(selectedSkus, () => {
      orderResult.value = null
    })

    const selectedLines = computed(() => {
      const selected = new Set(selectedSkus.value)
      return recommendations.value.filter(l => selected.has(l.sku))
    })

    const allocated = computed(() => {
      return selectedLines.value.reduce((sum, l) => sum + l.lineCost, 0)
    })

    const remaining = computed(() => {
      return Math.max(0, (toNumber(budget.value) ?? 0) - allocated.value)
    })

    const orderLeadTime = computed(() => {
      if (selectedLines.value.length === 0) return null
      return Math.max(...selectedLines.value.map(l => l.leadTimeDays))
    })

    const formatMoney = (amount) => formatCurrency(amount, currentCurrency.value)
    const formatExactMoney = (amount) => formatCurrencyWithDecimals(amount, currentCurrency.value, 2)

    const loadForecasts = async () => {
      try {
        loading.value = true
        error.value = null
        forecasts.value = await api.getDemandForecasts()
        const defaultBudget = Math.round((maxBudget.value * 0.25) / BUDGET_STEP) * BUDGET_STEP
        budget.value = Math.min(defaultBudget, maxBudget.value)
      } catch (err) {
        error.value = 'Failed to load demand forecasts: ' + err.message
      } finally {
        loading.value = false
      }
    }

    const placeOrder = async () => {
      if (submitting.value || selectedLines.value.length === 0) return
      submitting.value = true
      orderError.value = null
      orderResult.value = null
      try {
        orderResult.value = await api.createRestockingOrder(
          selectedLines.value.map(l => ({ sku: l.sku, quantity: l.quantity }))
        )
      } catch (err) {
        orderError.value = t('restocking.orderFailed')
      } finally {
        submitting.value = false
      }
    }

    onMounted(loadForecasts)

    return {
      t,
      translateProductName,
      BUDGET_STEP,
      loading,
      error,
      budget,
      maxBudget,
      recommendations,
      selectedSkus,
      selectedLines,
      allocated,
      remaining,
      orderLeadTime,
      submitting,
      orderError,
      orderResult,
      formatMoney,
      formatExactMoney,
      placeOrder
    }
  }
}
</script>

<style scoped>
.budget-control {
  display: grid;
  grid-template-columns: auto 1fr auto;
  align-items: center;
  gap: 1rem;
}

.budget-bound {
  font-size: 0.813rem;
  font-weight: 600;
  color: #455669;
}

.budget-slider {
  width: 100%;
  accent-color: #0A151E;
  cursor: pointer;
}

.empty-state {
  text-align: center;
  padding: 2rem;
  color: #455669;
  font-size: 0.938rem;
}

.restocking-table .col-select {
  width: 70px;
}

.restocking-table .col-number {
  text-align: right;
  white-space: nowrap;
}

.restocking-table input[type='checkbox'] {
  cursor: pointer;
}

.restocking-table tfoot td {
  border-top: 1px solid #DFE4EC;
  color: #0A151E;
}

.footer-label {
  text-align: right;
  font-weight: 600;
  color: #455669;
  text-transform: uppercase;
  font-size: 0.75rem;
  letter-spacing: 0.05em;
}

.order-confirmation {
  display: flex;
  align-items: center;
  gap: 1rem;
  flex-wrap: wrap;
  margin-top: 1rem;
  padding: 1rem;
  background: #f0fdf4;
  border: 1px solid #bbf7d0;
  border-radius: 8px;
  color: #065f46;
}

.confirmation-title {
  font-weight: 600;
}

.confirmation-number {
  font-weight: 700;
  color: #0A151E;
}

.confirmation-link {
  margin-left: auto;
  color: #077C84;
  font-weight: 500;
  text-decoration: none;
}

.confirmation-link:hover {
  color: #173044;
  text-decoration: underline;
}

.actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 1rem;
}

.place-order-btn {
  padding: 0.625rem 1.25rem;
  background: #173044;
  color: white;
  border: 1px solid #0A151E;
  border-radius: 8px;
  font-size: 0.875rem;
  font-weight: 600;
  cursor: pointer;
  transition: background-color 0.15s ease;
}

.place-order-btn:hover:not(:disabled) {
  background: #0A151E;
}

.place-order-btn:disabled {
  background: #DFE4EC;
  border-color: #DFE4EC;
  color: #455669;
  cursor: not-allowed;
}
</style>
