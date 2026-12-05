#pragma once

#include <algorithm>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <deque>
#include <future>
#include <mutex>
#include <thread>
#include <vector>

namespace egp {

class WorkerPool {
public:
    explicit WorkerPool(unsigned count) : count_(count) {
        threads_.reserve(count - 1);
        for (unsigned index = 1; index < count; ++index) {
            threads_.emplace_back([this](std::stop_token stop) {
                for (;;) {
                    std::packaged_task<void()> task;
                    {
                        std::unique_lock lock(mutex_);
                        if (!ready_.wait(lock, stop, [this] { return !queue_.empty(); })) {
                            return;
                        }
                        task = std::move(queue_.front());
                        queue_.pop_front();
                    }
                    task();
                }
            });
        }
    }

    unsigned count() const { return count_; }

    template<class F>
    std::future<void> submit(F&& function, bool priority = true) {
        std::packaged_task<void()> task(std::forward<F>(function));
        auto future = task.get_future();
        {
            std::scoped_lock lock(mutex_);
            if (priority) {
                queue_.push_front(std::move(task));
            } else {
                queue_.push_back(std::move(task));
            }
        }
        ready_.notify_one();
        return future;
    }

    void join(std::future<void>& future) {
        using namespace std::chrono_literals;
        while (future.wait_for(0ms) != std::future_status::ready) {
            std::packaged_task<void()> task;
            {
                std::scoped_lock lock(mutex_);
                if (!queue_.empty()) {
                    task = std::move(queue_.front());
                    queue_.pop_front();
                }
            }
            if (task.valid()) {
                task();
            } else {
                future.wait_for(1ms);
            }
        }
        future.get();
    }

    template<class F>
    void parallel(std::size_t size, const F& function, bool priority = true) {
        if (size < 2 || count_ == 1) {
            for (std::size_t index = 0; index < size; ++index) {
                function(index);
            }
            return;
        }
        std::atomic_size_t next = 0;
        auto run = [&] {
            for (std::size_t index = next.fetch_add(1); index < size; index = next.fetch_add(1)) {
                function(index);
            }
        };
        std::vector<std::future<void>> futures;
        futures.reserve(std::min<std::size_t>(size, count_) - 1);
        std::exception_ptr error;
        try {
            for (std::size_t index = 1; index < std::min<std::size_t>(size, count_); ++index) {
                futures.push_back(submit(run, priority));
            }
            run();
        } catch (...) {
            error = std::current_exception();
        }
        for (auto& future : futures) {
            try {
                join(future);
            } catch (...) {
                if (!error) error = std::current_exception();
            }
        }
        if (error) std::rethrow_exception(error);
    }

private:
    unsigned count_;
    std::mutex mutex_;
    std::condition_variable_any ready_;
    std::deque<std::packaged_task<void()>> queue_;
    std::vector<std::jthread> threads_;
};

} // namespace egp
