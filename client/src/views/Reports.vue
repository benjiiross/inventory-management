<template>
  <div class="reports">
    <div class="page-header">
      <h2>{{ t('reports.title') }}</h2>
      <p>{{ t('reports.description') }}</p>
    </div>

    <div v-if="loading" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="error">{{ t('reports.loadError') }}: {{ error }}</div>
    <div v-else-if="monthlyRows.length === 0" class="no-data">{{ t('reports.noData') }}</div>
    <div v-else>
      <!-- Quarterly Performance -->
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('reports.quarterly.title') }}</h3>
        </div>
        <div class="table-container">
          <table>
            <thead>
              <tr>
                <th>{{ t('reports.quarterly.quarter') }}</th>
                <th>{{ t('reports.quarterly.totalOrders') }}</th>
                <th>{{ t('reports.quarterly.totalRevenue') }}</th>
                <th>{{ t('reports.quarterly.avgOrderValue') }}</th>
                <th>{{ t('reports.quarterly.fulfillmentRate') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="q in quarterlyRows" :key="q.quarter">
                <td><strong>{{ q.label }}</strong></td>
                <td>{{ q.total_orders }}</td>
                <td>{{ formatCurrency(q.total_revenue, currentCurrency) }}</td>
                <td>{{ formatCurrency(q.avg_order_value, currentCurrency) }}</td>
                <td>
                  <span :class="['badge', q.badgeClass]">{{ q.fulfillment_rate }}%</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Monthly Trends Chart -->
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('reports.trend.title') }}</h3>
        </div>
        <div class="chart-container">
          <div class="bar-chart" role="img" :aria-label="t('reports.trend.chartLabel')">
            <div v-for="m in monthlyRows" :key="m.month" class="bar-wrapper">
              <div class="bar-container">
                <div
                  class="bar"
                  :style="{ height: m.barHeight + '%' }"
                  :title="m.tooltip"
                ></div>
              </div>
              <div class="bar-label">{{ m.label }}</div>
            </div>
          </div>
        </div>
      </div>

      <!-- Month-over-Month Comparison -->
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('reports.monthOverMonth.title') }}</h3>
        </div>
        <div class="table-container">
          <table>
            <thead>
              <tr>
                <th>{{ t('reports.monthOverMonth.month') }}</th>
                <th>{{ t('reports.monthOverMonth.orders') }}</th>
                <th>{{ t('reports.monthOverMonth.revenue') }}</th>
                <th>{{ t('reports.monthOverMonth.change') }}</th>
                <th>{{ t('reports.monthOverMonth.growthRate') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="m in monthlyRows" :key="m.month">
                <td><strong>{{ m.label }}</strong></td>
                <td>{{ m.order_count }}</td>
                <td>{{ formatCurrency(m.revenue, currentCurrency) }}</td>
                <td><span :class="m.changeClass">{{ m.changeText }}</span></td>
                <td><span :class="m.changeClass">{{ m.growthText }}</span></td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Summary Stats -->
      <div class="stats-grid">
        <div class="stat-card">
          <div class="stat-label">{{ t('reports.summary.totalRevenue') }}</div>
          <div class="stat-value">{{ formatCurrency(totalRevenue, currentCurrency) }}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">{{ t('reports.summary.avgMonthlyRevenue') }}</div>
          <div class="stat-value">{{ formatCurrency(avgMonthlyRevenue, currentCurrency) }}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">{{ t('reports.summary.totalOrders') }}</div>
          <div class="stat-value">{{ totalOrders }}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">{{ t('reports.summary.bestQuarter') }}</div>
          <div class="stat-value">{{ bestQuarter }}</div>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import { ref, computed, watch, onMounted } from 'vue'
import { api } from '../api'
import { useFilters } from '../composables/useFilters'
import { useI18n } from '../composables/useI18n'
import { formatCurrency } from '../utils/currency'

export default {
  name: 'Reports',
  setup() {
    const { t, currentLocale, currentCurrency } = useI18n()

    const loading = ref(true)
    const error = ref(null)
    const quarterlyData = ref([])
    const monthlyData = ref([])

    // Use shared filters
    const {
      selectedPeriod,
      selectedLocation,
      selectedCategory,
      selectedStatus,
      getCurrentFilters
    } = useFilters()

    // Only the latest request may update state when filters change quickly
    let latestRequest = 0

    const loadData = async () => {
      const requestId = ++latestRequest
      loading.value = true
      error.value = null
      try {
        const filters = getCurrentFilters()
        const [quarterly, monthly] = await Promise.all([
          api.getQuarterlyReport(filters),
          api.getMonthlyTrends(filters)
        ])
        if (requestId !== latestRequest) return
        quarterlyData.value = Array.isArray(quarterly) ? quarterly : []
        monthlyData.value = Array.isArray(monthly) ? monthly : []
      } catch (err) {
        if (requestId !== latestRequest) return
        console.error('Failed to load reports:', err)
        error.value = err.message
      } finally {
        if (requestId === latestRequest) {
          loading.value = false
        }
      }
    }

    // Watch for filter changes and reload data
    watch([selectedPeriod, selectedLocation, selectedCategory, selectedStatus], () => {
      loadData()
    })

    const dateLocale = computed(() => (currentLocale.value === 'ja' ? 'ja-JP' : 'en-US'))

    // 'Q1-2025' -> localized quarter name; raw string when the format is unexpected
    const formatQuarter = (quarter) => {
      const match = /^Q(\d)-(\d{4})$/.exec(quarter)
      if (!match) return quarter
      return t('reports.quarterLabel', { n: match[1], year: match[2] })
    }

    // '2025-01' -> localized short month and year; raw string when the date is invalid
    const formatMonth = (monthStr) => {
      const [year, month] = String(monthStr).split('-')
      const date = new Date(Number(year), Number(month) - 1, 1)
      if (isNaN(date.getTime())) return monthStr
      return date.toLocaleDateString(dateLocale.value, { year: 'numeric', month: 'short' })
    }

    const getFulfillmentClass = (rate) => {
      if (rate >= 90) return 'success'
      if (rate >= 75) return 'warning'
      return 'danger'
    }

    const quarterlyRows = computed(() => {
      return quarterlyData.value.map(q => ({
        ...q,
        label: formatQuarter(q.quarter),
        badgeClass: getFulfillmentClass(q.fulfillment_rate)
      }))
    })

    const maxRevenue = computed(() => {
      return monthlyData.value.reduce((max, m) => Math.max(max, m.revenue), 0)
    })

    const monthlyRows = computed(() => {
      return monthlyData.value.map((m, index) => {
        const label = formatMonth(m.month)
        const prev = index > 0 ? monthlyData.value[index - 1] : null
        const diff = prev ? m.revenue - prev.revenue : 0

        let changeText = '-'
        let growthText = '-'
        let changeClass = ''

        if (prev) {
          const sign = diff > 0 ? '+' : diff < 0 ? '-' : ''
          changeText = sign + formatCurrency(Math.abs(diff), currentCurrency.value)

          if (prev.revenue === 0) {
            growthText = t('reports.monthOverMonth.notApplicable')
          } else {
            const rate = (diff / prev.revenue) * 100
            growthText = (rate > 0 ? '+' : '') + rate.toFixed(1) + '%'
          }

          if (diff > 0) changeClass = 'positive-change'
          else if (diff < 0) changeClass = 'negative-change'
        }

        return {
          ...m,
          label,
          changeText,
          growthText,
          changeClass,
          barHeight: maxRevenue.value > 0 ? (m.revenue / maxRevenue.value) * 100 : 0,
          tooltip: `${label}: ${formatCurrency(m.revenue, currentCurrency.value)}`
        }
      })
    })

    const totalRevenue = computed(() => {
      return monthlyData.value.reduce((sum, m) => sum + m.revenue, 0)
    })

    const avgMonthlyRevenue = computed(() => {
      return monthlyData.value.length > 0 ? totalRevenue.value / monthlyData.value.length : 0
    })

    const totalOrders = computed(() => {
      return monthlyData.value.reduce((sum, m) => sum + m.order_count, 0)
    })

    const bestQuarter = computed(() => {
      if (quarterlyData.value.length === 0) return '-'
      const best = quarterlyData.value.reduce((top, q) => (q.total_revenue > top.total_revenue ? q : top))
      return formatQuarter(best.quarter)
    })

    onMounted(() => {
      loadData()
    })

    return {
      t,
      loading,
      error,
      currentCurrency,
      formatCurrency,
      quarterlyRows,
      monthlyRows,
      totalRevenue,
      avgMonthlyRevenue,
      totalOrders,
      bestQuarter
    }
  }
}
</script>

<style scoped>
.chart-container {
  padding: 2rem 1rem;
  min-height: 300px;
}

.bar-chart {
  display: flex;
  align-items: flex-end;
  justify-content: space-around;
  height: 250px;
  gap: 0.5rem;
}

.bar-wrapper {
  display: flex;
  flex-direction: column;
  align-items: center;
  flex: 1;
  max-width: 80px;
}

.bar-container {
  height: 200px;
  display: flex;
  align-items: flex-end;
  width: 100%;
}

.bar {
  width: 100%;
  background: linear-gradient(to top, #173044 0%, #077C84 100%);
  border-radius: 4px 4px 0 0;
  transition: height 0.3s, opacity 0.2s;
  cursor: pointer;
}

.bar:hover {
  opacity: 0.85;
}

.bar-label {
  font-size: 0.75rem;
  color: #455669;
  text-align: center;
  transform: rotate(-45deg);
  white-space: nowrap;
  margin-top: 1.5rem;
}

.positive-change {
  color: #059669;
  font-weight: 600;
}

.negative-change {
  color: #dc2626;
  font-weight: 600;
}

.no-data {
  text-align: center;
  padding: 2rem;
  color: #455669;
  font-size: 0.938rem;
}
</style>
